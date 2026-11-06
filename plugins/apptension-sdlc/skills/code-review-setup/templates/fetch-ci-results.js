'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

// Review jobs come from the workflow that calls this script; every other job in the run is CI.
function isReviewJob(name) {
  return String(name || '').startsWith('Review / ') || name === 'Automated Code Review';
}

// GitHub's API occasionally answers one request with a 5xx or drops the connection
// while every CI job is green. Retry those transient failures a bounded number of
// times; an HTTP 4xx answer (404, 403, ...) fails at once, except a 429 and GitHub's
// secondary rate limit, which clear on their own.
const GH_RETRY_DELAYS_MS = [2_000, 4_000, 8_000];

function ghErrorText(error) {
  return [error?.message, error?.stderr, error?.stdout]
    .map((part) => (Buffer.isBuffer(part) ? part.toString('utf8') : part))
    .filter((part) => typeof part === 'string')
    .join('\n');
}

function isTransientGhError(error) {
  const text = ghErrorText(error);
  if (/HTTP 5\d\d\b/.test(text)) return true;
  if (/HTTP 429\b/.test(text) || /secondary rate limit/i.test(text)) return true;
  if (/HTTP 4\d\d\b/.test(text)) return false;
  // `gh` is Go: its transport errors read `dial tcp …`, `lookup <host> …`, `write tcp …` rather
  // than Node's E-codes, so match Go's net-error shapes as a class, not one phrase at a time.
  return /ECONNRESET|ETIMEDOUT|ECONNREFUSED|EAI_AGAIN|ENOTFOUND|\b(?:dial|read|write) tcp\b|\blookup \S+|no such host|name resolution|network is unreachable|broken pipe|connection reset|connection refused|timed? ?out|TLS handshake|unexpected EOF|stream error/i.test(text);
}

function withGhRetry(gh, sleep, delaysMs = GH_RETRY_DELAYS_MS) {
  return (argv) => {
    for (let attempt = 0; ; attempt += 1) {
      try {
        return gh(argv);
      } catch (error) {
        if (!isTransientGhError(error)) throw error;
        if (attempt >= delaysMs.length) {
          const detail = ghErrorText(error).trim();
          throw new Error(`gh ${argv.join(' ')} failed after ${attempt + 1} attempts: ${detail}`, { cause: error });
        }
        process.stderr.write(`gh ${argv.join(' ')} failed transiently (attempt ${attempt + 1}); retrying in ${delaysMs[attempt]}ms\n`);
        sleep(delaysMs[attempt]);
      }
    }
  };
}

function failedJobsFrom(ciJobs) {
  const failed = [];
  for (const job of ciJobs) {
    if (job.conclusion !== 'failure' && job.conclusion !== 'timed_out') continue;
    failed.push({ name: job.name || 'unknown', conclusion: job.conclusion });
  }
  return failed;
}

function resolveCiResults(jobs, { url, failedLog = '' } = {}) {
  const ciJobs = (jobs || []).filter((job) => !isReviewJob(job.name));
  const unfinishedJobs = ciJobs.filter((job) => job.status !== 'completed').map((job) => job.name);
  const completedJobs = ciJobs.filter((job) => job.status === 'completed');
  const conclusions = completedJobs.map((job) => job.conclusion);

  let status = 'completed';
  if (!ciJobs.length) status = 'unknown';
  else if (unfinishedJobs.length) status = 'pending';

  let conclusion = null;
  if (ciJobs.length) {
    if (conclusions.some((value) => value === 'failure' || value === 'timed_out')) conclusion = 'failure';
    else if (conclusions.includes('cancelled')) conclusion = 'cancelled';
    else conclusion = 'success';
  }

  return {
    status,
    conclusion,
    url: url || null,
    failedJobs: failedJobsFrom(completedJobs),
    failedLog,
    unfinishedJobs,
  };
}

function renderCiResults(result) {
  const lines = [
    '# CI workflow test results',
    '',
    `status: ${result.status}`,
    `conclusion: ${result.conclusion || ''}`,
    `url: ${result.url || ''}`,
  ];
  if (result.status === 'unknown') {
    lines.push(
      '',
      'No CI job found in any attempt of this run. Treat the tests as unknown and do not run the suite.',
    );
    return `${lines.join('\n')}\n`;
  }
  if (result.unfinishedJobs.length) {
    lines.push('', '## Unfinished jobs', '');
    for (const name of result.unfinishedJobs) lines.push(`- ${name}`);
    lines.push(
      '',
      'The CI run has not finished. Do not run the test suite; read this file instead.',
    );
  }
  if (result.failedJobs.length) {
    lines.push('', '## Failed jobs', '');
    for (const job of result.failedJobs) {
      lines.push(`### ${job.name}`, '', `conclusion: ${job.conclusion}`, '');
    }
  }
  if (result.failedLog) {
    lines.push('## Failed step log', '', '```', result.failedLog.replace(/```/g, "'''").trimEnd(), '```', '');
  }
  return `${lines.join('\n')}\n`;
}

function readAttempt(gh, repo, runId, attempt) {
  const run = JSON.parse(gh(['run', 'view', String(runId), '--repo', repo, '--attempt', String(attempt), '--json', 'jobs,url']));
  if (!Array.isArray(run.jobs)) throw new Error(`Invalid run view response for attempt ${attempt}`);
  return run;
}

// A rerun's attempt lists only the jobs that ran again, so a job's current result sits in the
// newest attempt that lists it. Read every attempt from the requested one down to 1, and keep
// each job name's entries from the newest attempt that lists that name. The URL is the
// requested attempt's.
function readRunJobs(gh, repo, runId, attempt) {
  if (!/^[1-9]\d*$/.test(String(attempt))) throw new Error(`attempt must be a positive integer, got "${attempt}"`);
  let url = null;
  const jobs = [];
  const kept = new Set();
  for (let n = Number(attempt); n >= 1; n -= 1) {
    const run = readAttempt(gh, repo, runId, n);
    if (n === Number(attempt)) url = run.url;
    const fresh = run.jobs.filter((job) => !kept.has(job.name));
    for (const job of fresh) kept.add(job.name);
    jobs.push(...fresh);
  }
  return { jobs, url };
}

// A job log is the whole job, setup steps included, and a test failure summary sits at its end.
// The CLI buffer holds a real log; the results file keeps the end of each one.
const GH_MAX_BUFFER_BYTES = 64 * 1024 * 1024;
const MAX_FAILED_LOG_CHARS = 64 * 1024;

function tailLog(log) {
  if (log.length <= MAX_FAILED_LOG_CHARS) return log;
  let start = log.length - MAX_FAILED_LOG_CHARS;
  if (log[start - 1] !== '\n') {
    const newline = log.indexOf('\n', start);
    if (newline !== -1 && newline + 1 < log.length) start = newline + 1;
  }
  return `[${start} characters cut from the start of the log]\n${log.slice(start)}`;
}

function collectCiResults({ gh: rawGh, repo, runId, attempt, sleep }) {
  const gh = withGhRetry(rawGh, sleep);
  const { jobs, url } = readRunJobs(gh, repo, runId, attempt);

  // Completed job logs are available per job through the Actions job endpoint,
  // while other jobs in the run are still going.
  const logs = [];
  for (const job of jobs) {
    if (isReviewJob(job.name) || job.status !== 'completed') continue;
    if (job.conclusion !== 'failure' && job.conclusion !== 'timed_out') continue;
    try {
      if (!Number.isSafeInteger(job.databaseId) || job.databaseId <= 0) throw new Error('Missing job id');
      logs.push(`${job.name}\n${tailLog(gh(['api', `repos/${repo}/actions/jobs/${job.databaseId}/logs`]))}`);
    } catch {
      logs.push(`${job.name}: failed-job log unavailable.`);
    }
  }
  return resolveCiResults(jobs, { url, failedLog: logs.join('\n') });
}

function writeCiResults({ out, result }) {
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, renderCiResults(result), 'utf8');
}

function blockingSleep(ms) {
  execFileSync('sleep', [String(ms / 1000)]);
}

const FLAGS = { '--repo': 'repo', '--run-id': 'runId', '--attempt': 'attempt', '--out': 'out' };

function parseArgs(argv) {
  const parsed = {};
  for (let i = 0; i < argv.length; i += 2) {
    const key = FLAGS[argv[i]];
    if (!key) throw new Error(`Unknown argument ${argv[i]}`);
    parsed[key] = argv[i + 1];
  }
  if (!parsed.repo || !parsed.runId || !parsed.attempt || !parsed.out) {
    throw new Error('Usage: %%FETCH_SCRIPT%%.%%EXT%% --repo owner/name --run-id ID --attempt N --out path');
  }
  return parsed;
}

if (require.main === module) {
  const args = parseArgs(process.argv.slice(2));
  const gh = (argv) => execFileSync('gh', argv, { encoding: 'utf8', maxBuffer: GH_MAX_BUFFER_BYTES });
  writeCiResults({
    out: args.out,
    result: collectCiResults({ gh, repo: args.repo, runId: args.runId, attempt: args.attempt, sleep: blockingSleep }),
  });
}

module.exports = {
  MAX_FAILED_LOG_CHARS,
  parseArgs,
  isReviewJob,
  withGhRetry,
  resolveCiResults,
  renderCiResults,
  collectCiResults,
  writeCiResults,
};
