const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const {
  MAX_FAILED_LOG_CHARS,
  parseArgs,
  isReviewJob,
  withGhRetry,
  resolveCiResults,
  renderCiResults,
  collectCiResults,
  writeCiResults,
} = require('./%%FETCH_SCRIPT%%.%%EXT%%');

function job(name, status, conclusion, extra = {}) {
  return { name, status, conclusion, ...extra };
}

function runView(jobs, url = 'https://example.test/runs/123') {
  return JSON.stringify({ jobs, url });
}

function viewArgs(attempt) {
  return ['run', 'view', '123', '--repo', 'acme/widgets', '--attempt', attempt, '--json', 'jobs,url'];
}

// A gh stub that answers `run view` per attempt and `api` per job log, and
// refuses anything else, so a stray `run list` fails the test.
function ghStub({ attempts = {}, logs = {} }) {
  const calls = [];
  const gh = (args) => {
    calls.push(args);
    if (args[0] === 'run' && args[1] === 'view') {
      const reply = attempts[args[args.indexOf('--attempt') + 1]];
      if (reply === undefined) throw new Error(`unexpected attempt in gh ${args.join(' ')}`);
      return reply;
    }
    if (args[0] === 'api') {
      const reply = logs[args[1]];
      if (reply instanceof Error) throw reply;
      if (reply === undefined) throw new Error(`unexpected gh ${args.join(' ')}`);
      return reply;
    }
    throw new Error(`unexpected gh ${args.join(' ')}`);
  };
  return { gh, calls };
}

const noSleep = () => {};

test('isReviewJob separates review jobs from CI jobs', () => {
  assert.equal(isReviewJob('Review / codex-review'), true);
  assert.equal(isReviewJob('Review / Review verdict'), true);
  assert.equal(isReviewJob('Automated Code Review'), true);
  assert.equal(isReviewJob('verify'), false);
  assert.equal(isReviewJob('Reviewer lint'), false);
});

test('resolveCiResults reports unknown when the run lists no CI job', () => {
  const expected = {
    status: 'unknown',
    conclusion: null,
    url: null,
    failedJobs: [],
    failedLog: '',
    unfinishedJobs: [],
  };

  assert.deepEqual(resolveCiResults([], {}), expected);
  assert.deepEqual(
    resolveCiResults([job('Review / codex-review', 'in_progress', ''), job('Automated Code Review', 'completed', 'success')], {}),
    expected,
  );
});

test('resolveCiResults records a CI job that has not completed as pending and names it', () => {
  const result = resolveCiResults(
    [
      job('verify', 'completed', 'success'),
      job('docs-lint', 'in_progress', ''),
      job('Review / codex-review', 'in_progress', ''),
    ],
    { url: 'https://example.test/runs/9' },
  );

  assert.equal(result.status, 'pending');
  assert.deepEqual(result.unfinishedJobs, ['docs-lint']);
  assert.equal(result.url, 'https://example.test/runs/9');
});

test('resolveCiResults keeps a completed success without treating it as pending', () => {
  const result = resolveCiResults(
    [job('Unit, build, E2E, and package', 'completed', 'success')],
    { url: 'https://example.test/runs/9' },
  );

  assert.equal(result.status, 'completed');
  assert.equal(result.conclusion, 'success');
  assert.equal(result.url, 'https://example.test/runs/9');
  assert.deepEqual(result.failedJobs, []);
  assert.deepEqual(result.unfinishedJobs, []);
});

test('resolveCiResults ranks failure over cancelled over success across CI jobs', () => {
  const conclusionOf = (...conclusions) =>
    resolveCiResults(conclusions.map((conclusion, i) => job(`job-${i}`, 'completed', conclusion)), {}).conclusion;

  assert.equal(conclusionOf('success', 'cancelled', 'failure'), 'failure');
  assert.equal(conclusionOf('success', 'timed_out'), 'failure');
  assert.equal(conclusionOf('success', 'cancelled'), 'cancelled');
  assert.equal(conclusionOf('success', 'skipped'), 'success');
});

test('resolveCiResults includes failing CI job names and log output, not review jobs', () => {
  const failedLog = 'npm test failed\nAssertionError: expected 1 to equal 2\n';
  const result = resolveCiResults(
    [
      job('Unit, build, E2E, and package', 'completed', 'failure'),
      job('lint', 'completed', 'timed_out'),
      job('docs', 'completed', 'success'),
      job('Review / codex-review', 'completed', 'failure'),
    ],
    { url: 'https://example.test/runs/7', failedLog },
  );

  assert.equal(result.status, 'completed');
  assert.equal(result.conclusion, 'failure');
  assert.deepEqual(result.failedJobs, [
    { name: 'Unit, build, E2E, and package', conclusion: 'failure' },
    { name: 'lint', conclusion: 'timed_out' },
  ]);
  assert.match(result.failedLog, /AssertionError/);
});

test('renderCiResults lists unfinished jobs and tells the reviewer not to run the suite', () => {
  const text = renderCiResults({
    status: 'pending',
    conclusion: 'success',
    url: null,
    failedJobs: [],
    failedLog: '',
    unfinishedJobs: ['docs-lint'],
  });

  assert.match(text, /^# CI workflow test results$/m);
  assert.match(text, /^status: pending$/m);
  assert.match(text, /^## Unfinished jobs$/m);
  assert.match(text, /^- docs-lint$/m);
  assert.match(text, /Do not run the test suite/);
  assert.doesNotMatch(text, /^## Failed jobs/m);
});

test('renderCiResults lists failing jobs for a completed failure', () => {
  const text = renderCiResults({
    status: 'completed',
    conclusion: 'failure',
    url: 'https://example.test/7',
    failedJobs: [{ name: 'Unit, build, E2E, and package', conclusion: 'failure' }],
    failedLog: 'AssertionError: expected 1 to equal 2\n',
    unfinishedJobs: [],
  });

  assert.match(text, /^status: completed$/m);
  assert.match(text, /^conclusion: failure$/m);
  assert.match(text, /^url: https:\/\/example\.test\/7$/m);
  assert.match(text, /Unit, build, E2E, and package/);
  assert.match(text, /AssertionError/);
  assert.doesNotMatch(text, /^## Unfinished jobs$/m);
});

test('collectCiResults reads its own run, not a run search by head SHA', () => {
  const { gh, calls } = ghStub({
    attempts: {
      1: runView([
        job('verify', 'completed', 'success', { databaseId: 11 }),
        job('Review / review-round', 'completed', 'success', { databaseId: 12 }),
        job('Review / codex-review', 'in_progress', '', { databaseId: 13 }),
      ]),
    },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.deepEqual(calls, [viewArgs('1')]);
  assert.equal(result.status, 'completed');
  assert.equal(result.conclusion, 'success');
  assert.equal(result.url, 'https://example.test/runs/123');
  assert.equal(result.failedLog, '');
  assert.deepEqual(result.unfinishedJobs, []);
});

test('collectCiResults fetches a failed CI job log by job id', () => {
  const { gh, calls } = ghStub({
    attempts: {
      1: runView([
        job('verify', 'completed', 'failure', { databaseId: 55 }),
        job('docs', 'completed', 'success', { databaseId: 57 }),
        job('Review / review-round', 'completed', 'failure', { databaseId: 58 }),
      ]),
    },
    logs: { 'repos/acme/widgets/actions/jobs/55/logs': 'AssertionError: expected 1 to equal 2\n' },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.deepEqual(calls.slice(1), [['api', 'repos/acme/widgets/actions/jobs/55/logs']]);
  assert.equal(result.status, 'completed');
  assert.equal(result.conclusion, 'failure');
  assert.deepEqual(result.failedJobs, [{ name: 'verify', conclusion: 'failure' }]);
  assert.match(result.failedLog, /^verify\nAssertionError: expected 1 to equal 2/);
});

test('collectCiResults fetches the log of every failed CI job', () => {
  const { gh, calls } = ghStub({
    attempts: {
      1: runView([
        job('verify', 'completed', 'failure', { databaseId: 55 }),
        job('lint', 'completed', 'timed_out', { databaseId: 56 }),
      ]),
    },
    logs: {
      'repos/acme/widgets/actions/jobs/55/logs': 'tests failed\n',
      'repos/acme/widgets/actions/jobs/56/logs': 'eslint timed out\n',
    },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.deepEqual(calls.slice(1), [
    ['api', 'repos/acme/widgets/actions/jobs/55/logs'],
    ['api', 'repos/acme/widgets/actions/jobs/56/logs'],
  ]);
  assert.match(result.failedLog, /^verify\ntests failed/);
  assert.match(result.failedLog, /^lint\neslint timed out/m);
});

test('collectCiResults lists a CI job still running as unfinished', () => {
  const { gh } = ghStub({
    attempts: {
      1: runView([job('verify', 'completed', 'success', { databaseId: 1 }), job('docs-lint', 'in_progress', '', { databaseId: 2 })]),
    },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.equal(result.status, 'pending');
  assert.deepEqual(result.unfinishedJobs, ['docs-lint']);
});

test('collectCiResults keeps a CI job result from an earlier attempt when a rerun of the review lists none', () => {
  const { gh, calls } = ghStub({
    attempts: {
      2: runView([job('Review / review-round', 'completed', 'success', { databaseId: 20 })]),
      1: runView([job('verify', 'completed', 'failure', { databaseId: 10 })]),
    },
    logs: { 'repos/acme/widgets/actions/jobs/10/logs': 'tests failed\n' },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '2', sleep: noSleep });

  assert.deepEqual(calls, [viewArgs('2'), viewArgs('1'), ['api', 'repos/acme/widgets/actions/jobs/10/logs']]);
  assert.equal(result.status, 'completed');
  assert.equal(result.conclusion, 'failure');
});

// A partial rerun lists only the jobs it ran again, so a failure it did not rerun
// stays in an earlier attempt.
test('collectCiResults keeps a failure that a partial rerun left out', () => {
  const { gh, calls } = ghStub({
    attempts: {
      2: runView(
        [
          job('test', 'completed', 'success', { databaseId: 21 }),
          job('Review / review-round', 'completed', 'success', { databaseId: 22 }),
        ],
        'https://example.test/runs/123/attempts/2',
      ),
      1: runView(
        [
          job('lint', 'completed', 'failure', { databaseId: 11 }),
          job('test', 'completed', 'failure', { databaseId: 12 }),
          job('Review / review-round', 'completed', 'success', { databaseId: 13 }),
        ],
        'https://example.test/runs/123/attempts/1',
      ),
    },
    logs: { 'repos/acme/widgets/actions/jobs/11/logs': 'eslint: 2 problems\n' },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '2', sleep: noSleep });

  assert.equal(result.status, 'completed');
  assert.equal(result.conclusion, 'failure');
  assert.equal(result.url, 'https://example.test/runs/123/attempts/2');
  assert.deepEqual(result.failedJobs, [{ name: 'lint', conclusion: 'failure' }]);
  assert.equal(result.failedLog, 'lint\neslint: 2 problems\n');
  assert.deepEqual(calls, [viewArgs('2'), viewArgs('1'), ['api', 'repos/acme/widgets/actions/jobs/11/logs']]);
});

test('collectCiResults lets a newer attempt success replace an older failure of the same job', () => {
  const { gh, calls } = ghStub({
    attempts: {
      2: runView([job('verify', 'completed', 'success', { databaseId: 21 })]),
      1: runView([job('verify', 'completed', 'failure', { databaseId: 11 })]),
    },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '2', sleep: noSleep });

  assert.equal(result.status, 'completed');
  assert.equal(result.conclusion, 'success');
  assert.deepEqual(result.failedJobs, []);
  assert.equal(result.failedLog, '');
  assert.deepEqual(calls, [viewArgs('2'), viewArgs('1')]);
});

test('collectCiResults keeps every job an attempt lists under one name', () => {
  const { gh } = ghStub({
    attempts: {
      2: runView([job('build', 'completed', 'success', { databaseId: 21 }), job('build', 'completed', 'failure', { databaseId: 22 })]),
      1: runView([job('build', 'completed', 'failure', { databaseId: 11 }), job('build', 'completed', 'failure', { databaseId: 12 })]),
    },
    logs: { 'repos/acme/widgets/actions/jobs/22/logs': 'build broke\n' },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '2', sleep: noSleep });

  assert.equal(result.conclusion, 'failure');
  assert.deepEqual(result.failedJobs, [{ name: 'build', conclusion: 'failure' }]);
  assert.equal(result.failedLog, 'build\nbuild broke\n');
});

test('collectCiResults steps down through every earlier attempt, newest first', () => {
  const reviewOnly = runView([job('Review / review-round', 'completed', 'success', { databaseId: 20 })]);
  const { gh, calls } = ghStub({
    attempts: {
      3: reviewOnly,
      2: reviewOnly,
      1: runView([job('verify', 'completed', 'success', { databaseId: 10 })]),
    },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '3', sleep: noSleep });

  assert.deepEqual(calls, [viewArgs('3'), viewArgs('2'), viewArgs('1')]);
  assert.equal(result.conclusion, 'success');
});

test('collectCiResults reports unknown when no attempt lists a CI job', () => {
  const { gh, calls } = ghStub({
    attempts: {
      1: runView([job('Review / review-round', 'completed', 'success', { databaseId: 20 }), job('Automated Code Review', 'completed', 'success')]),
    },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.deepEqual(calls, [viewArgs('1')]);
  assert.equal(result.status, 'unknown');
  assert.equal(result.conclusion, null);
  const text = renderCiResults(result);
  assert.doesNotMatch(text, /conclusion: success/);
  assert.match(text, /No CI job found in any attempt of this run\. Treat the tests as unknown and do not run the suite\./);
});

test('collectCiResults reports unknown after a rerun steps down past attempt 1', () => {
  const reviewOnly = runView([job('Review / review-round', 'completed', 'success', { databaseId: 20 })]);
  const { gh, calls } = ghStub({ attempts: { 2: reviewOnly, 1: reviewOnly } });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '2', sleep: noSleep });

  assert.deepEqual(calls, [viewArgs('2'), viewArgs('1')]);
  assert.equal(result.status, 'unknown');
  assert.equal(result.conclusion, null);
});

test('collectCiResults keeps a failed job whose log cannot be read', () => {
  for (const message of ['HTTP 404: Not Found', 'HTTP 403: Resource not accessible by integration']) {
    const { gh } = ghStub({
      attempts: { 1: runView([job('verify', 'completed', 'failure', { databaseId: 55 })]) },
      logs: { 'repos/acme/widgets/actions/jobs/55/logs': new Error(message) },
    });

    const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

    assert.equal(result.status, 'completed', message);
    assert.equal(result.conclusion, 'failure', message);
    assert.deepEqual(result.failedJobs, [{ name: 'verify', conclusion: 'failure' }], message);
    assert.match(result.failedLog, /verify: failed-job log unavailable/, message);
  }
});

test('collectCiResults keeps a failed job that has no job id', () => {
  const { gh } = ghStub({ attempts: { 1: runView([job('verify', 'completed', 'failure')]) } });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.equal(result.conclusion, 'failure');
  assert.match(result.failedLog, /verify: failed-job log unavailable/);
});

// A job log is the whole job, setup steps included, so it can be far larger than the
// failure summary at its end.
function largeLog(summary) {
  const noise = 'setup step output line that a green step prints\n'.repeat(Math.ceil((1.5 * 1024 * 1024) / 48));
  return `${noise}${summary}`;
}

test('collectCiResults keeps the tail of a log larger than the cap', () => {
  const summary = 'AssertionError: expected 1 to equal 2\n';
  const log = largeLog(summary);
  assert.ok(log.length > 1024 * 1024);
  assert.ok(log.length > MAX_FAILED_LOG_CHARS);
  const { gh } = ghStub({
    attempts: { 1: runView([job('verify', 'completed', 'failure', { databaseId: 55 })]) },
    logs: { 'repos/acme/widgets/actions/jobs/55/logs': log },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.deepEqual(result.failedJobs, [{ name: 'verify', conclusion: 'failure' }]);
  const [name, marker, ...body] = result.failedLog.split('\n');
  const cut = Number(marker.match(/^\[(\d+) characters cut from the start of the log\]$/)?.[1]);
  const kept = body.join('\n');
  assert.equal(name, 'verify');
  assert.ok(cut > 0, `no truncation marker in "${marker}"`);
  assert.ok(kept.length <= MAX_FAILED_LOG_CHARS);
  assert.ok(log.endsWith(kept), 'failedLog keeps the end of the log');
  assert.equal(log.length - kept.length, cut, 'the marker counts every character that was cut');
  assert.equal(log[cut - 1], '\n', 'the cut falls on a line boundary');
  assert.ok(kept.endsWith(summary));
});

test('collectCiResults caps each failed job log on its own', () => {
  const { gh } = ghStub({
    attempts: {
      1: runView([
        job('verify', 'completed', 'failure', { databaseId: 55 }),
        job('lint', 'completed', 'failure', { databaseId: 56 }),
      ]),
    },
    logs: {
      'repos/acme/widgets/actions/jobs/55/logs': largeLog('verify summary\n'),
      'repos/acme/widgets/actions/jobs/56/logs': largeLog('lint summary\n'),
    },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.match(result.failedLog, /^verify\n\[\d+ characters cut from the start of the log\]\n[\s\S]*verify summary\n\nlint\n\[\d+ characters cut from the start of the log\]\n[\s\S]*lint summary\n$/);
});

test('collectCiResults keeps a log within the cap whole, with no marker', () => {
  const log = 'x'.repeat(MAX_FAILED_LOG_CHARS - 1) + '\n';
  const { gh } = ghStub({
    attempts: { 1: runView([job('verify', 'completed', 'failure', { databaseId: 55 })]) },
    logs: { 'repos/acme/widgets/actions/jobs/55/logs': log },
  });

  const result = collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt: '1', sleep: noSleep });

  assert.equal(result.failedLog, `verify\n${log}`);
});

// The CLI adapter is the only place that runs gh, so a stubbed gh cannot show that it
// reads a job log larger than Node's 1 MiB default output buffer.
test('the CLI reads a job log larger than 1 MiB and keeps its failure summary', { skip: process.platform === 'win32' }, () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-cli-'));
  try {
    const bin = path.join(dir, 'bin');
    fs.mkdirSync(bin);
    // An extensionless file takes its module type from the nearest package.json.
    fs.writeFileSync(path.join(bin, 'package.json'), '{"type":"commonjs"}\n');
    const jobs = [{ name: 'verify', status: 'completed', conclusion: 'failure', databaseId: 55 }];
    const log = largeLog('AssertionError: expected 1 to equal 2\n');
    fs.writeFileSync(path.join(dir, 'log.txt'), log);
    fs.writeFileSync(
      path.join(bin, 'gh'),
      [
        `#!${process.execPath}`,
        "const fs = require('node:fs');",
        "if (process.argv[2] === 'api') process.stdout.write(fs.readFileSync(process.env.FAKE_GH_LOG, 'utf8'));",
        "else process.stdout.write(process.env.FAKE_GH_VIEW);",
        '',
      ].join('\n'),
      { mode: 0o755 },
    );
    const out = path.join(dir, 'out', 'ci-results.md');

    const run = spawnSync(
      process.execPath,
      [path.join(__dirname, '%%FETCH_SCRIPT%%.%%EXT%%'), '--repo', 'acme/widgets', '--run-id', '123', '--attempt', '1', '--out', out],
      {
        encoding: 'utf8',
        env: {
          ...process.env,
          PATH: `${bin}${path.delimiter}${process.env.PATH}`,
          FAKE_GH_LOG: path.join(dir, 'log.txt'),
          FAKE_GH_VIEW: JSON.stringify({ jobs, url: 'https://example.test/runs/123' }),
        },
      },
    );

    assert.equal(run.status, 0, run.stderr);
    const text = fs.readFileSync(out, 'utf8');
    assert.doesNotMatch(text, /failed-job log unavailable/);
    assert.match(text, /^### verify$/m);
    assert.match(text, /^\[\d+ characters cut from the start of the log\]$/m);
    assert.match(text, /AssertionError: expected 1 to equal 2\n```/);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('collectCiResults retries a transient gh failure on the run read', (t) => {
  t.mock.method(process.stderr, 'write', () => true);
  const sleeps = [];
  let reads = 0;
  const gh = (args) => {
    reads += 1;
    if (reads === 1) throw new Error('HTTP 502: Bad Gateway');
    assert.deepEqual(args, viewArgs('1'));
    return runView([job('verify', 'completed', 'success', { databaseId: 1 })]);
  };

  const result = collectCiResults({
    gh,
    repo: 'acme/widgets',
    runId: '123',
    attempt: '1',
    sleep: (ms) => sleeps.push(ms),
  });

  assert.equal(result.conclusion, 'success');
  assert.deepEqual(sleeps, [2000]);
});

test('collectCiResults rejects an attempt that is not a positive integer', () => {
  const { gh, calls } = ghStub({});

  for (const attempt of ['0', '-1', '1.5', 'abc', '']) {
    assert.throws(
      () => collectCiResults({ gh, repo: 'acme/widgets', runId: '123', attempt, sleep: noSleep }),
      /attempt must be a positive integer/,
    );
  }
  assert.deepEqual(calls, []);
});

test('withGhRetry retries a 5xx and throws a 4xx at once', (t) => {
  const stderr = t.mock.method(process.stderr, 'write', () => true);
  const sleeps = [];
  const sleep = (ms) => sleeps.push(ms);

  let failures = 0;
  const flaky = withGhRetry(() => {
    failures += 1;
    if (failures <= 2) throw new Error('HTTP 502: Bad Gateway');
    return 'ok';
  }, sleep);
  assert.equal(flaky(['run', 'view']), 'ok');
  assert.deepEqual(sleeps, [2000, 4000]);
  assert.equal(stderr.mock.callCount(), 2);

  // A 4xx is final even when its text also reads like a network error.
  for (const message of ['HTTP 404: Not Found', 'HTTP 403: Forbidden, request timed out upstream']) {
    sleeps.length = 0;
    const rejected = withGhRetry(() => {
      throw new Error(message);
    }, sleep);
    assert.throws(() => rejected(['run', 'view']), /HTTP 40[34]/);
    assert.deepEqual(sleeps, [], message);
  }
});

test('withGhRetry retries a 429 and a secondary rate limit, while any other 4xx still throws at once', (t) => {
  t.mock.method(process.stderr, 'write', () => true);
  for (const message of ['HTTP 429: Too Many Requests', 'HTTP 403: You have exceeded a secondary rate limit']) {
    const sleeps = [];
    let failures = 0;
    const limited = withGhRetry(() => {
      failures += 1;
      if (failures === 1) throw new Error(message);
      return 'ok';
    }, (ms) => sleeps.push(ms));

    assert.equal(limited(['api', 'x']), 'ok', message);
    assert.deepEqual(sleeps, [2000], message);
  }

  const sleeps = [];
  const missing = withGhRetry(() => {
    throw new Error('HTTP 404: Not Found');
  }, (ms) => sleeps.push(ms));
  assert.throws(() => missing(['api', 'x']), /HTTP 404/);
  assert.deepEqual(sleeps, []);
});

test('withGhRetry retries a reset and a timeout, then gives up after the last delay', (t) => {
  t.mock.method(process.stderr, 'write', () => true);
  const sleeps = [];
  let calls = 0;
  const gh = withGhRetry(
    () => {
      calls += 1;
      throw calls === 1 ? new Error('read tcp 10.0.0.1:443: connection reset by peer') : new Error('net/http: request canceled (Client.Timeout exceeded) i/o timeout');
    },
    (ms) => sleeps.push(ms),
    [10, 20],
  );

  assert.throws(() => gh(['api', 'x']), /failed after 3 attempts/);
  assert.equal(calls, 3);
  assert.deepEqual(sleeps, [10, 20]);
});

test('writeCiResults writes the file and does not throw when CI is pending', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-results-'));
  const out = path.join(dir, 'ci-results.md');
  writeCiResults({
    out,
    result: {
      status: 'pending',
      conclusion: null,
      url: null,
      failedJobs: [],
      failedLog: '',
      unfinishedJobs: ['docs-lint'],
    },
  });
  const text = fs.readFileSync(out, 'utf8');
  assert.match(text, /^status: pending$/m);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('parseArgs requires --repo, --run-id, --attempt and --out and rejects --wait', () => {
  const full = ['--repo', 'o/n', '--run-id', '123', '--attempt', '2', '--out', '/tmp/out.md'];

  assert.deepEqual(parseArgs(full), { repo: 'o/n', runId: '123', attempt: '2', out: '/tmp/out.md' });
  for (let i = 0; i < full.length; i += 2) {
    const without = full.filter((_, index) => index !== i && index !== i + 1);
    assert.throws(() => parseArgs(without), /Usage: %%FETCH_SCRIPT%%\.%%EXT%%/, `missing ${full[i]}`);
  }
  assert.throws(() => parseArgs(['--wait', ...full]), /Unknown argument --wait/);
});
