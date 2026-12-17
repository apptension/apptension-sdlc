'use strict';

const fs = require('node:fs');

const GATE_CONTEXT = 'Automated Code Review';
const SUBMITTED_REVIEW_STATES = new Set(['APPROVED', 'COMMENTED', 'CHANGES_REQUESTED']);
const DECISIVE_HUMAN_STATES = new Set(['APPROVED', 'CHANGES_REQUESTED', 'DISMISSED']);
const WRITE_PERMISSIONS = new Set(['admin', 'maintain', 'write']);
const PENDING_STATUS_STATES = new Set(['pending', 'expected']);
const DESCRIPTION_LIMIT = 140;

function canStartQuote(line, i, previous) {
  const beforeOk = i === 0 || line[i - 1] === ' ' || line[i - 1] === '\t' || line[i - 1] === '[' || line[i - 1] === ',';
  const prevOk = previous === '' || '-:[,'.includes(previous);
  return beforeOk && prevOk;
}

function stripComment(line) {
  let quote = '';
  let previous = '';
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (quote === "'") {
      if (ch === "'" && line[i + 1] === "'") {
        i += 1;
        continue;
      }
      if (ch === "'") quote = '';
    } else if (quote === '"') {
      if (ch === '\\') {
        i += 1;
        continue;
      }
      if (ch === '"') quote = '';
    } else if (ch === '#' && (i === 0 || line[i - 1] === ' ' || line[i - 1] === '\t')) {
      return line.slice(0, i).trimEnd();
    } else if ((ch === "'" || ch === '"') && canStartQuote(line, i, previous)) {
      quote = ch;
    }
    if (ch !== ' ' && ch !== '\t' && !quote) previous = ch;
  }
  if (quote) throw new Error(`Unterminated ${quote} quoted string in overlay.`);
  return line.trimEnd();
}

function parseSingleQuoted(text, lineNo) {
  let out = '';
  for (let i = 1; i < text.length; i += 1) {
    const ch = text[i];
    if (ch === "'") {
      if (text[i + 1] === "'") {
        out += "'";
        i += 1;
        continue;
      }
      if (i === text.length - 1) return out;
      throw new Error(`Line ${lineNo}: invalid single-quoted string.`);
    }
    out += ch;
  }
  throw new Error(`Line ${lineNo}: invalid single-quoted string.`);
}

function parseScalar(raw, lineNo) {
  const text = raw.trim();
  if (!text) return null;
  if (text.startsWith("'")) return parseSingleQuoted(text, lineNo);
  if (text.startsWith('"')) {
    if (!text.endsWith('"') || text.length < 2) throw new Error(`Line ${lineNo}: invalid double-quoted string.`);
    return JSON.parse(text);
  }
  if ('&*!|>{%@`[]'.includes(text[0])) {
    throw new Error(`Line ${lineNo}: unsupported YAML construct.`);
  }
  if (text === 'true' || text === 'True' || text === 'TRUE') return true;
  if (text === 'false' || text === 'False' || text === 'FALSE') return false;
  if (text === 'null' || text === 'Null' || text === 'NULL' || text === '~') return null;
  if (/^[-+]?[0-9]+$/.test(text)) return Number.parseInt(text, 10);
  return text;
}

function splitKeyValue(text, lineNo) {
  const match = text.match(/^([A-Za-z0-9_-]+)\s*:(.*)$/);
  if (!match) throw new Error(`Line ${lineNo}: expected key: value.`);
  return { key: match[1], rest: match[2].trim() };
}

function collectYamlLines(yamlText) {
  const lines = [];
  const rawLines = yamlText.replace(/\r\n/g, '\n').split('\n');
  for (let i = 0; i < rawLines.length; i += 1) {
    const raw = rawLines[i];
    const lineNo = i + 1;
    const stripped = raw.replace(/^ +/, '');
    const indent = raw.length - stripped.length;
    if (raw.slice(0, indent).includes('\t') || stripped.startsWith('\t')) {
      throw new Error(`Line ${lineNo}: tabs are not allowed in overlay YAML.`);
    }
    if (!stripped.trim() || stripped.startsWith('#')) continue;
    if (/^(?:---|\.\.\.)(?:\s|$)/.test(stripped)) {
      throw new Error(`Line ${lineNo}: multi-document YAML is not supported.`);
    }
    const content = stripComment(stripped);
    if (content) lines.push({ lineNo, indent, text: content });
  }
  return lines;
}

function addEntryField(current, text, lineNo) {
  const { key, rest } = splitKeyValue(text, lineNo);
  if (Object.prototype.hasOwnProperty.call(current.fields, key)) {
    throw new Error(`Line ${lineNo}: duplicate key ${key}.`);
  }
  current.fields[key] = key === 'login' || key === 'check' ? parseScalar(rest, lineNo) : null;
  current.lastKey = key;
  current.lastWasEmpty = rest === '';
}

function isSequenceLine(text) {
  return text === '-' || text.startsWith('- ');
}

function isNestedUnderUnknownKey(current, indent) {
  return (
    current.fieldIndent !== null &&
    indent > current.fieldIndent &&
    current.lastWasEmpty &&
    current.lastKey !== 'login' &&
    current.lastKey !== 'check'
  );
}

function damerauLevenshtein(left, right) {
  const rows = left.length;
  const cols = right.length;
  const dp = Array.from({ length: rows + 1 }, () => new Array(cols + 1).fill(0));
  for (let i = 0; i <= rows; i += 1) dp[i][0] = i;
  for (let j = 0; j <= cols; j += 1) dp[0][j] = j;
  for (let i = 1; i <= rows; i += 1) {
    for (let j = 1; j <= cols; j += 1) {
      const cost = left[i - 1] === right[j - 1] ? 0 : 1;
      let best = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && left[i - 1] === right[j - 2] && left[i - 2] === right[j - 1]) {
        best = Math.min(best, dp[i - 2][j - 2] + 1);
      }
      dp[i][j] = best;
    }
  }
  return dp[rows][cols];
}

function nearMissKey(key, allowed) {
  const lower = key.toLowerCase();
  let best = null;
  for (let i = 0; i < allowed.length; i += 1) {
    const known = allowed[i];
    const dist = damerauLevenshtein(lower, known.toLowerCase());
    if (dist <= 2 && dist * 2 < known.length) {
      if (!best || dist < best.dist) best = { dist, known };
    }
  }
  return best ? best.known : null;
}

function parseReviewerEntries(listLines) {
  const itemIndent = listLines[0].indent;
  const rawEntries = [];
  let current = null;
  for (const entry of listLines) {
    if (entry.indent === itemIndent && isSequenceLine(entry.text)) {
      current = { lineNo: entry.lineNo, fields: {}, fieldIndent: null, lastKey: null, lastWasEmpty: false };
      rawEntries.push(current);
      const afterDash = entry.text.slice(1).trim();
      if (afterDash) {
        current.fieldIndent = entry.indent + entry.text.indexOf(afterDash);
        addEntryField(current, afterDash, entry.lineNo);
      }
      continue;
    }
    if (!current || entry.indent <= itemIndent) {
      throw new Error(`Line ${entry.lineNo}: invalid indentation under review.reviewers.`);
    }
    if (current.fieldIndent === null) {
      current.fieldIndent = entry.indent;
    }
    if (isNestedUnderUnknownKey(current, entry.indent)) continue;
    if (entry.indent !== current.fieldIndent) {
      throw new Error(`Line ${entry.lineNo}: invalid indentation under review.reviewers.`);
    }
    addEntryField(current, entry.text, entry.lineNo);
  }
  return rawEntries;
}

function validateReviewerEntry(entry, index, seen) {
  const { lineNo, fields } = entry;
  for (const key of Object.keys(fields)) {
    if (key === 'login' || key === 'check') continue;
    const suggestion = nearMissKey(key, ['login', 'check']);
    if (suggestion) {
      throw new Error(`Line ${lineNo}: review.reviewers[${index}] has unknown key ${key}; did you mean ${suggestion}?`);
    }
  }
  const { login } = fields;
  if (typeof login !== 'string' || !login.trim()) {
    throw new Error(`Line ${lineNo}: review.reviewers[${index}].login must be a non-empty string.`);
  }
  if (login !== login.trim()) {
    throw new Error(`Line ${lineNo}: review.reviewers[${index}].login must not have surrounding spaces.`);
  }
  const lowered = login.toLowerCase();
  if (seen.has(lowered)) {
    throw new Error(`Line ${lineNo}: duplicate reviewer login ${login}.`);
  }
  seen.add(lowered);

  if (!Object.prototype.hasOwnProperty.call(fields, 'check')) {
    return { login, check: null };
  }
  const rawCheck = fields.check;
  if (typeof rawCheck !== 'string' || !rawCheck.trim()) {
    throw new Error(`Line ${lineNo}: review.reviewers[${index}].check must be a non-empty string.`);
  }
  if (rawCheck !== rawCheck.trim()) {
    throw new Error(`Line ${lineNo}: review.reviewers[${index}].check must not have surrounding spaces.`);
  }
  if (rawCheck === GATE_CONTEXT) {
    throw new Error(
      `Line ${lineNo}: review.reviewers[${index}].check must not be ${GATE_CONTEXT}, the status this gate reports.`,
    );
  }
  return { login, check: rawCheck };
}

function findUniqueKeyIndex(lines, indent, pattern, duplicateMsg) {
  let found = -1;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i].indent === indent && pattern.test(lines[i].text)) {
      if (found !== -1) throw new Error(duplicateMsg);
      found = i;
    }
  }
  return found;
}

function extractReviewListLines(lines) {
  const reviewIdx = findUniqueKeyIndex(lines, 0, /^review\s*:/, 'Overlay declares duplicate review sections.');
  if (reviewIdx === -1) throw new Error('Overlay does not declare review.reviewers.');
  const reviewLine = lines[reviewIdx];
  if (splitKeyValue(reviewLine.text, reviewLine.lineNo).rest) {
    throw new Error(`Line ${reviewLine.lineNo}: review must be a mapping.`);
  }
  const reviewChildren = [];
  for (let i = reviewIdx + 1; i < lines.length && lines[i].indent > 0; i += 1) {
    reviewChildren.push(lines[i]);
  }
  if (reviewChildren.length === 0) throw new Error('Overlay review section is empty.');
  const childIndent = reviewChildren[0].indent;
  const reviewersIdx = findUniqueKeyIndex(
    reviewChildren,
    childIndent,
    /^reviewers\s*:/,
    'Overlay declares duplicate review.reviewers keys.',
  );
  if (reviewersIdx === -1) throw new Error('Overlay review section does not declare reviewers.');
  const reviewersLine = reviewChildren[reviewersIdx];
  const reviewersRest = splitKeyValue(reviewersLine.text, reviewersLine.lineNo).rest;
  if (reviewersRest === '[]') throw new Error('Overlay review.reviewers is empty.');
  if (reviewersRest) throw new Error(`Line ${reviewersLine.lineNo}: review.reviewers must be a list.`);
  const listLines = [];
  for (let i = reviewersIdx + 1; i < reviewChildren.length; i += 1) {
    const child = reviewChildren[i];
    if (child.indent > childIndent || (child.indent === childIndent && isSequenceLine(child.text))) {
      listLines.push(child);
      continue;
    }
    break;
  }
  if (listLines.length === 0) throw new Error('Overlay review.reviewers is empty.');
  return listLines;
}

function parseReviewersFromOverlay(yamlText) {
  if (typeof yamlText !== 'string') {
    return { ok: false, reviewers: [], error: 'Overlay content is not text.' };
  }
  try {
    const lines = collectYamlLines(yamlText);
    const listLines = extractReviewListLines(lines);
    const rawEntries = parseReviewerEntries(listLines);
    const seen = new Set();
    const reviewers = rawEntries.map((entry, index) => validateReviewerEntry(entry, index, seen));
    if (reviewers.length === 0) {
      return { ok: false, reviewers: [], error: 'Overlay review.reviewers is empty.' };
    }
    return { ok: true, reviewers, error: null };
  } catch (error) {
    return { ok: false, reviewers: [], error: error.message };
  }
}

function loadReviewersFromFile(overlayPath) {
  let content;
  try {
    content = fs.readFileSync(overlayPath, 'utf8');
  } catch (error) {
    return { ok: false, reviewers: [], error: `Cannot read ${overlayPath}: ${error.message}` };
  }
  return parseReviewersFromOverlay(content);
}

function parsePositiveInt(value) {
  if (typeof value === 'number' && Number.isInteger(value) && value > 0) return value;
  if (typeof value === 'string' && /^[1-9][0-9]*$/.test(value.trim())) {
    return Number.parseInt(value.trim(), 10);
  }
  return null;
}

function isSelfGateEvent({ eventName, payload }) {
  if (eventName === 'check_run') {
    return payload?.check_run?.name === GATE_CONTEXT;
  }
  if (eventName === 'status') {
    return payload?.context === GATE_CONTEXT;
  }
  return false;
}

function expectedAppSlug(login) {
  const lowered = String(login || '').toLowerCase();
  if (!lowered.endsWith('[bot]') || lowered.length <= 5) return null;
  return lowered.slice(0, -5);
}

function isEventRelevant({ eventName, payload, reviewers }) {
  const configuredChecks = new Set(reviewers.map((r) => r.check).filter(Boolean));
  if (eventName === 'check_run') {
    const name = payload?.check_run?.name;
    if (!name || name === GATE_CONTEXT) {
      return { relevant: false, reason: 'Ignoring gate or unnamed check run.' };
    }
    if (!configuredChecks.has(name)) {
      return { relevant: false, reason: `Check run "${name}" is not a configured reviewer check.` };
    }
    const eventSlug = String(payload?.check_run?.app?.slug || '').toLowerCase();
    if (eventSlug) {
      const matchesApp = reviewers.some(
        (reviewer) => reviewer.check === name && expectedAppSlug(reviewer.login) === eventSlug,
      );
      if (!matchesApp) {
        return { relevant: false, reason: `Check run "${name}" from app "${eventSlug}" does not match a configured reviewer.` };
      }
    }
    return { relevant: true, reason: null };
  }
  if (eventName === 'status') {
    const context = payload?.context;
    if (!context || context === GATE_CONTEXT) {
      return { relevant: false, reason: 'Ignoring gate or unnamed commit status.' };
    }
    if (!configuredChecks.has(context)) {
      return { relevant: false, reason: `Commit status "${context}" is not a configured reviewer check.` };
    }
    return { relevant: true, reason: null };
  }
  return { relevant: true, reason: null };
}

async function openPullNumbers({ github, owner, repo }) {
  const pulls = await github.paginate(github.rest.pulls.list, {
    owner,
    repo,
    state: 'open',
    per_page: 100,
  });
  return uniquePullNumbers(pulls);
}

async function openPullNumbersForSha({ github, owner, repo, headSha }) {
  if (typeof headSha !== 'string' || !headSha) return [];
  const target = headSha.toLowerCase();
  const pulls = await github.paginate(github.rest.pulls.list, {
    owner,
    repo,
    state: 'open',
    per_page: 100,
  });
  return pulls
    .filter((pr) => pr?.head?.sha?.toLowerCase() === target && parsePositiveInt(pr.number) !== null)
    .map((pr) => pr.number);
}

function uniquePullNumbers(items) {
  return [...new Set((items || []).map((pr) => parsePositiveInt(pr?.number)).filter(Boolean))];
}

function resolveFromListOrSha({ github, owner, repo, pullRequests, headSha }) {
  const fromEvent = uniquePullNumbers(pullRequests);
  if (fromEvent.length > 0) return Promise.resolve(fromEvent);
  return openPullNumbersForSha({ github, owner, repo, headSha });
}

async function resolvePullNumbers({ github, owner, repo, eventName, payload = {}, relayPrNumber = null }) {
  if (eventName === 'pull_request_target') {
    const num = parsePositiveInt(payload.pull_request && payload.pull_request.number);
    return num ? [num] : [];
  }
  if (eventName === 'workflow_dispatch') {
    const num = parsePositiveInt(payload.inputs && payload.inputs.pr_number);
    if (!num) throw new Error('workflow_dispatch input pr_number must be a positive integer.');
    return [num];
  }
  if (eventName === 'workflow_run') {
    const hinted = parsePositiveInt(relayPrNumber);
    if (hinted) return [hinted];
    const run = payload.workflow_run || {};
    return resolveFromListOrSha({ github, owner, repo, pullRequests: run.pull_requests, headSha: run.head_sha });
  }
  if (eventName === 'check_run') {
    const run = payload.check_run || {};
    return resolveFromListOrSha({ github, owner, repo, pullRequests: run.pull_requests, headSha: run.head_sha });
  }
  if (eventName === 'status') {
    return openPullNumbersForSha({ github, owner, repo, headSha: payload.sha });
  }
  if (eventName === 'push') {
    return openPullNumbers({ github, owner, repo });
  }
  return [];
}

function latestCheckRunForReviewer(checkRuns, reviewer) {
  const slug = expectedAppSlug(reviewer.login);
  if (!slug || !reviewer.check || reviewer.check === GATE_CONTEXT) return null;
  let latest = null;
  let latestId = -1;
  for (const run of Array.isArray(checkRuns) ? checkRuns : []) {
    if (run?.name !== reviewer.check) continue;
    if (String(run?.app?.slug || '').toLowerCase() !== slug) continue;
    const runId = Number.isInteger(run.id) ? run.id : 0;
    if (!latest || runId >= latestId) {
      latest = run;
      latestId = runId;
    }
  }
  return latest;
}

function commitStatusForReviewer(commitStatuses, reviewer) {
  if (!reviewer.check || reviewer.check === GATE_CONTEXT) return null;
  const loginLower = reviewer.login.toLowerCase();
  for (const status of Array.isArray(commitStatuses) ? commitStatuses : []) {
    if (status?.context !== reviewer.check) continue;
    if (String(status?.creator?.login || '').toLowerCase() !== loginLower) continue;
    return status;
  }
  return null;
}

function describeRun(run) {
  const status = String(run.status || 'pending').toLowerCase();
  const completed = status === 'completed';
  const conclusion = String(run.conclusion || 'unknown').toLowerCase();
  return { completed, passed: completed && conclusion === 'success', detail: completed ? conclusion : status };
}

function describeCommitStatus(status) {
  const state = String(status.state || 'unknown').toLowerCase();
  const completed = !PENDING_STATUS_STATES.has(state);
  return { completed, passed: completed && state === 'success', detail: state };
}

function timeOf(value) {
  const parsed = Date.parse(String(value || ''));
  return Number.isNaN(parsed) ? null : parsed;
}

// An app can report one check both as a check run and as a commit status. The
// newer of the two decides: a rerun that started after an older success keeps
// the check from passing while it runs and after it concludes without success,
// and a success reported after an older attempt started passes. When the two
// cannot be ordered, both must pass.
function checkSignalState(reviewer, checkRuns, commitStatuses) {
  const run = latestCheckRunForReviewer(checkRuns, reviewer);
  const status = commitStatusForReviewer(commitStatuses, reviewer);
  if (!run && !status) {
    return { present: false, completed: false, passed: false, summary: `${reviewer.check}: pending` };
  }
  const runInfo = run ? describeRun(run) : null;
  const statusInfo = status ? describeCommitStatus(status) : null;
  let decided;
  if (!runInfo || !statusInfo) {
    decided = runInfo || statusInfo;
  } else {
    const runAt = timeOf(runInfo.completed ? run.completed_at : run.started_at);
    const statusAt = timeOf(status.updated_at || status.created_at);
    if (runAt == null || statusAt == null || runAt === statusAt) {
      const blocking = [runInfo, statusInfo].find((info) => !info.completed) ||
        [runInfo, statusInfo].find((info) => !info.passed) ||
        runInfo;
      decided = {
        completed: runInfo.completed && statusInfo.completed,
        passed: runInfo.passed && statusInfo.passed,
        detail: blocking.detail,
      };
    } else {
      decided = runAt > statusAt ? runInfo : statusInfo;
    }
  }
  return {
    present: true,
    completed: decided.completed,
    passed: decided.passed,
    summary: `${reviewer.check}: ${decided.detail || 'unknown'}`,
  };
}

function humanApprovedCandidates(reviews, headSha, prAuthor) {
  const authorLower = String(prAuthor || '').toLowerCase();
  const sorted = (Array.isArray(reviews) ? reviews : [])
    .filter((review) => {
      if (!review?.submitted_at) return false;
      if (String(review.commit_id || '').toLowerCase() !== headSha) return false;
      const login = review.user?.login;
      if (!login) return false;
      if (review.user?.type === 'Bot' || login.toLowerCase().endsWith('[bot]')) return false;
      if (authorLower && login.toLowerCase() === authorLower) return false;
      return DECISIVE_HUMAN_STATES.has(String(review.state || '').toUpperCase());
    })
    .slice()
    .sort((a, b) => {
      const timeCmp = String(a.submitted_at).localeCompare(String(b.submitted_at));
      if (timeCmp !== 0) return timeCmp;
      return (a.id || 0) - (b.id || 0);
    });

  const latestByUser = new Map();
  for (const review of sorted) {
    const login = review.user.login;
    latestByUser.set(login.toLowerCase(), {
      login,
      state: String(review.state).toUpperCase(),
    });
  }
  return [...latestByUser.values()]
    .filter((entry) => entry.state === 'APPROVED')
    .map((entry) => entry.login);
}

function clampDescription(text) {
  if (text.length <= DESCRIPTION_LIMIT) return text;
  return `${text.slice(0, DESCRIPTION_LIMIT - 3)}...`;
}

async function evaluateGate({
  reviewers,
  headSha,
  prAuthor = '',
  reviews = [],
  checkRuns = [],
  commitStatuses = [],
  hasWriteAccess,
}) {
  const sha = String(headSha || '').toLowerCase();

  for (const reviewer of reviewers) {
    const loginLower = reviewer.login.toLowerCase();
    const hasSubmittedReview = (Array.isArray(reviews) ? reviews : []).some(
      (review) =>
        review?.submitted_at != null &&
        String(review.commit_id || '').toLowerCase() === sha &&
        String(review.user?.login || '').toLowerCase() === loginLower &&
        SUBMITTED_REVIEW_STATES.has(String(review.state || '').toUpperCase()),
    );
    if (hasSubmittedReview) {
      return {
        state: 'success',
        reason: 'named-review',
        description: clampDescription(`Reviewed on head by ${reviewer.login}`),
      };
    }

    if (reviewer.check) {
      const signal = checkSignalState(reviewer, checkRuns, commitStatuses);
      if (signal.passed) {
        return {
          state: 'success',
          reason: 'named-check-success',
          description: clampDescription(`Review check "${reviewer.check}" succeeded for ${reviewer.login}`),
        };
      }
    }
  }

  if (typeof hasWriteAccess === 'function') {
    const candidates = humanApprovedCandidates(reviews, sha, prAuthor);
    for (const login of candidates) {
      let allowed = false;
      try {
        allowed = Boolean(await hasWriteAccess(login));
      } catch {
        allowed = false;
      }
      if (allowed) {
        return {
          state: 'success',
          reason: 'maintainer-approval',
          description: clampDescription(`Approved on head by maintainer ${login} (human-merge fallback)`),
        };
      }
    }
  }

  const allDeclareCheck = reviewers.every((reviewer) => Boolean(reviewer.check));
  if (allDeclareCheck) {
    const signals = reviewers.map((reviewer) => checkSignalState(reviewer, checkRuns, commitStatuses));
    if (signals.every((signal) => signal.present && signal.completed)) {
      const detail = signals.map((signal) => signal.summary).join(', ');
      return {
        state: 'failure',
        reason: 'all-checks-non-passing',
        description: clampDescription(`No configured reviewer passed (${detail})`),
      };
    }
  }

  return {
    state: 'pending',
    reason: 'waiting-for-review',
    description: clampDescription('Waiting for review from configured external reviewers'),
  };
}

function makeWriteAccessChecker({ github, owner, repo }) {
  const cache = new Map();
  return async (username) => {
    const key = username.toLowerCase();
    if (cache.has(key)) return cache.get(key);
    let allowed = false;
    try {
      const { data } = await github.rest.repos.getCollaboratorPermissionLevel({
        owner,
        repo,
        username,
      });
      allowed = WRITE_PERMISSIONS.has(String(data?.permission || '').toLowerCase());
    } catch {
      allowed = false;
    }
    cache.set(key, allowed);
    return allowed;
  };
}

async function evaluateAndPostPull({ github, owner, repo, pullNumber, reviewers, targetUrl }) {
  const { data: pull } = await github.rest.pulls.get({
    owner,
    repo,
    pull_number: pullNumber,
  });
  if (pull.state !== 'open') {
    return { skipped: true, reason: `Pull request #${pullNumber} is ${pull.state}.` };
  }
  const headSha = pull.head?.sha;
  if (!headSha) {
    throw new Error(`Pull request #${pullNumber} has no head SHA.`);
  }
  const [reviews, checkRuns, commitStatuses] = await Promise.all([
    github.paginate(github.rest.pulls.listReviews, {
      owner,
      repo,
      pull_number: pullNumber,
      per_page: 100,
    }),
    github.paginate(github.rest.checks.listForRef, {
      owner,
      repo,
      ref: headSha,
      per_page: 100,
    }),
    github.paginate(
      github.rest.repos.getCombinedStatusForRef,
      {
        owner,
        repo,
        ref: headSha,
        per_page: 100,
      },
      (response) => response.data?.statuses || [],
    ),
  ]);
  const verdict = await evaluateGate({
    reviewers,
    headSha,
    prAuthor: pull.user?.login || '',
    reviews,
    checkRuns,
    commitStatuses,
    hasWriteAccess: makeWriteAccessChecker({ github, owner, repo }),
  });
  await github.rest.repos.createCommitStatus({
    owner,
    repo,
    sha: headSha,
    state: verdict.state,
    context: GATE_CONTEXT,
    description: verdict.description,
    target_url: targetUrl,
  });
  return { skipped: false, pullNumber, headSha, ...verdict };
}

async function postConfigFailure({ github, owner, repo, pullNumbers, message, targetUrl }) {
  const description = clampDescription(`External review gate misconfigured: ${message}`);
  for (const pullNumber of pullNumbers) {
    try {
      const { data: pull } = await github.rest.pulls.get({
        owner,
        repo,
        pull_number: pullNumber,
      });
      if (pull.state !== 'open' || !pull.head?.sha) continue;
      await github.rest.repos.createCommitStatus({
        owner,
        repo,
        sha: pull.head.sha,
        state: 'failure',
        context: GATE_CONTEXT,
        description,
        target_url: targetUrl,
      });
    } catch (error) {
      console.warn(`Could not post failure status for PR #${pullNumber}: ${error.message}`);
    }
  }
}

module.exports = {
  GATE_CONTEXT,
  DESCRIPTION_LIMIT,
  parseReviewersFromOverlay,
  loadReviewersFromFile,
  parsePositiveInt,
  isSelfGateEvent,
  isEventRelevant,
  resolvePullNumbers,
  evaluateGate,
  makeWriteAccessChecker,
  evaluateAndPostPull,
  postConfigFailure,
};
