const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const {
  parseClaudeExecution,
  parseCodexRollout,
  findCodexRollout,
  summaryLine,
  record,
} = require('./ai-telemetry.%%EXT%%');

function claudeExecution(result) {
  return JSON.stringify([
    { type: 'system', subtype: 'init', model: 'claude-sonnet-5-5' },
    { type: 'assistant', message: { content: [] } },
    { type: 'result', subtype: 'success', ...result },
  ]);
}

const CLAUDE_RESULT = {
  num_turns: 12,
  duration_ms: 134000,
  total_cost_usd: 0.0832,
  usage: {
    input_tokens: 41200,
    cache_read_input_tokens: 18000,
    cache_creation_input_tokens: 2500,
    output_tokens: 3100,
  },
  modelUsage: {
    'claude-haiku-5-5': { outputTokens: 40 },
    'claude-sonnet-5-5': { outputTokens: 3060 },
  },
};

function rolloutLine(timestamp, type, payload) {
  return JSON.stringify({ timestamp, type, payload });
}

function tokenCount(timestamp, usage) {
  return rolloutLine(timestamp, 'event_msg', {
    type: 'token_count',
    info: usage ? { total_token_usage: usage, last_token_usage: usage } : null,
  });
}

const CODEX_ROLLOUT = [
  rolloutLine('2026-11-30T10:00:00.000Z', 'session_meta', { id: 'abc' }),
  rolloutLine('2026-11-30T10:00:01.000Z', 'turn_context', { model: 'gpt-6-luna', effort: 'max' }),
  tokenCount('2026-11-30T10:00:02.000Z', null),
  tokenCount('2026-11-30T10:00:30.000Z', {
    input_tokens: 10000, cached_input_tokens: 4000, output_tokens: 900, reasoning_output_tokens: 600, total_tokens: 10900,
  }),
  tokenCount('2026-11-30T10:01:40.500Z', {
    input_tokens: 52000, cached_input_tokens: 30000, output_tokens: 4100, reasoning_output_tokens: 2500, total_tokens: 56100,
  }),
].join('\n');

test('reads tokens, turns, duration, cost and model from a Claude execution file', () => {
  assert.deepEqual(parseClaudeExecution(claudeExecution(CLAUDE_RESULT)), {
    model: 'claude-sonnet-5-5',
    tokens: { input: 41200, cachedInput: 18000, cacheWrite: 2500, output: 3100, reasoning: 0 },
    turns: 12,
    durationMs: 134000,
    costUsd: 0.0832,
  });
});

test('reads a Claude execution file that wraps its messages in an object', () => {
  const wrapped = JSON.stringify({ messages: JSON.parse(claudeExecution(CLAUDE_RESULT)) });
  assert.equal(parseClaudeExecution(wrapped).turns, 12);
});

test('counts a missing or non-numeric Claude field as zero, and a missing cost as null', () => {
  const parsed = parseClaudeExecution(claudeExecution({
    num_turns: true,
    usage: { input_tokens: '5', output_tokens: 7, cache_read_input_tokens: null },
  }));
  assert.deepEqual(parsed, {
    model: null,
    tokens: { input: 0, cachedInput: 0, cacheWrite: 0, output: 7, reasoning: 0 },
    turns: 0,
    durationMs: 0,
    costUsd: null,
  });
});

test('rejects a Claude execution file with no result message, or that is not JSON', () => {
  assert.throws(() => parseClaudeExecution('[{"type":"assistant"}]'), /no result message/);
  assert.throws(() => parseClaudeExecution(''), /not JSON/);
  assert.throws(() => parseClaudeExecution('{"type":"result"'), /not JSON/);
});

test('reads the last token total, model requests and duration from a Codex rollout', () => {
  assert.deepEqual(parseCodexRollout(CODEX_ROLLOUT), {
    model: 'gpt-6-luna',
    tokens: { input: 22000, cachedInput: 30000, cacheWrite: 0, output: 4100, reasoning: 2500 },
    turns: 2,
    durationMs: 100500,
    costUsd: null,
  });
});

test('skips a malformed or truncated Codex rollout line', () => {
  const truncated = `${CODEX_ROLLOUT}\nnot json\n{"timestamp":"2026-11-30T10:02:00.000Z","type":"event_msg","payload":{"type":"tok`;
  assert.equal(parseCodexRollout(truncated).tokens.output, 4100);
});

test('rejects a Codex rollout with no token count', () => {
  const noUsage = [CODEX_ROLLOUT.split('\n')[0], tokenCount('2026-11-30T10:00:02.000Z', null)].join('\n');
  assert.throws(() => parseCodexRollout(noUsage), /no token count/);
  assert.throws(() => parseCodexRollout(''), /no token count/);
});

test('finds the newest Codex rollout under the sessions directory', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'codex-home-'));
  assert.equal(findCodexRollout(home), null, 'no sessions directory');
  const day = path.join(home, 'sessions', '2026', '11', '30');
  fs.mkdirSync(day, { recursive: true });
  const older = path.join(day, 'rollout-2026-11-30T10-00-00-a.jsonl');
  const newer = path.join(day, 'rollout-2026-11-30T10-05-00-b.jsonl');
  fs.writeFileSync(older, CODEX_ROLLOUT);
  fs.writeFileSync(newer, CODEX_ROLLOUT);
  fs.writeFileSync(path.join(day, 'notes.jsonl'), '');
  fs.utimesSync(older, new Date('2026-11-30T10:00:00Z'), new Date('2026-11-30T10:00:00Z'));
  fs.utimesSync(newer, new Date('2026-11-30T10:05:00Z'), new Date('2026-11-30T10:05:00Z'));
  assert.equal(findCodexRollout(home), newer);
});

function workdir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'ai-telemetry-'));
}

function baseEnv(dir, extra) {
  return {
    AI_TELEMETRY_WORKFLOW: 'automated-code-review',
    AI_TELEMETRY_MODEL: 'sonnet',
    AI_TELEMETRY_EFFORT: '',
    AI_TELEMETRY_SUBJECT: 'pr',
    AI_TELEMETRY_NUMBER: '123',
    AI_TELEMETRY_HEAD_SHA: 'a'.repeat(40),
    AI_TELEMETRY_OUT: path.join(dir, 'ai-telemetry', 'ai-telemetry.json'),
    GITHUB_RUN_ID: '9001',
    GITHUB_RUN_ATTEMPT: '2',
    GITHUB_STEP_SUMMARY: path.join(dir, 'summary.md'),
    ...extra,
  };
}

const NOW = new Date('2026-11-30T12:00:00Z');

test('writes the Claude record and its summary line', () => {
  const dir = workdir();
  const execution = path.join(dir, 'claude-execution-output.json');
  fs.writeFileSync(execution, claudeExecution(CLAUDE_RESULT));
  const env = baseEnv(dir, { AI_TELEMETRY_PROVIDER: 'claude', AI_TELEMETRY_EXECUTION_FILE: execution });

  const written = record(env, NOW);

  const saved = JSON.parse(fs.readFileSync(env.AI_TELEMETRY_OUT, 'utf8'));
  assert.deepEqual(saved, written);
  assert.deepEqual(saved, {
    schema: 1,
    workflow: 'automated-code-review',
    provider: 'claude',
    model: 'claude-sonnet-5-5',
    configuredModel: 'sonnet',
    effort: null,
    subject: { kind: 'pr', number: 123 },
    run: { id: '9001', attempt: 2, headSha: 'a'.repeat(40) },
    status: 'ok',
    reason: null,
    tokens: { input: 41200, cachedInput: 18000, cacheWrite: 2500, output: 3100, reasoning: 0 },
    turns: 12,
    durationMs: 134000,
    costUsd: 0.0832,
    recordedAt: '2026-11-30T12:00:00.000Z',
  });
  assert.equal(
    fs.readFileSync(env.GITHUB_STEP_SUMMARY, 'utf8'),
    'AI telemetry · claude claude-sonnet-5-5 (effort default) · PR #123 · 41.2k in / 18.0k cached / 3.1k out · 12 turns · 2m 14s · $0.0832\n',
  );
});

test('writes the Codex record from the newest rollout in CODEX_HOME', () => {
  const dir = workdir();
  const day = path.join(dir, 'codex-home', 'sessions', '2026', '11', '30');
  fs.mkdirSync(day, { recursive: true });
  fs.writeFileSync(path.join(day, 'rollout-x.jsonl'), CODEX_ROLLOUT);
  const env = baseEnv(dir, {
    AI_TELEMETRY_PROVIDER: 'codex',
    AI_TELEMETRY_MODEL: 'gpt-6-luna',
    AI_TELEMETRY_EFFORT: 'max',
    AI_TELEMETRY_SUBJECT: 'issue',
    AI_TELEMETRY_NUMBER: '77',
    AI_TELEMETRY_HEAD_SHA: '',
    CODEX_HOME: path.join(dir, 'codex-home'),
  });

  const written = record(env, NOW);

  assert.equal(written.status, 'ok');
  assert.deepEqual(written.subject, { kind: 'issue', number: 77 });
  assert.equal(written.run.headSha, null);
  assert.equal(written.effort, 'max');
  assert.equal(written.costUsd, null);
  assert.equal(
    summaryLine(written),
    'AI telemetry · codex gpt-6-luna (effort max) · issue #77 · 22.0k in / 30.0k cached / 4.1k out · 2 turns · 1m 41s · cost not reported',
  );
});

test('records telemetry as unavailable, and never throws, when the provider output is missing', () => {
  const dir = workdir();
  const cases = [
    { AI_TELEMETRY_PROVIDER: 'claude', AI_TELEMETRY_EXECUTION_FILE: '' },
    { AI_TELEMETRY_PROVIDER: 'claude', AI_TELEMETRY_EXECUTION_FILE: path.join(dir, 'missing.json') },
    { AI_TELEMETRY_PROVIDER: 'codex', CODEX_HOME: path.join(dir, 'no-home') },
    { AI_TELEMETRY_PROVIDER: 'gemini' },
  ];
  for (const extra of cases) {
    const env = baseEnv(dir, extra);
    const written = record(env, NOW);
    assert.equal(written.status, 'unavailable', JSON.stringify(extra));
    assert.ok(written.reason, 'an unavailable record names its reason');
    assert.deepEqual(written.tokens, { input: 0, cachedInput: 0, cacheWrite: 0, output: 0, reasoning: 0 });
    assert.match(summaryLine(written), /^AI telemetry · unavailable · PR #123 · /);
  }
});

test('reads a blank or malformed subject number and run attempt as null', () => {
  const dir = workdir();
  const env = baseEnv(dir, { AI_TELEMETRY_PROVIDER: 'gemini', AI_TELEMETRY_NUMBER: 'abc', GITHUB_RUN_ATTEMPT: '' });
  const written = record(env, NOW);
  assert.equal(written.subject.number, null);
  assert.equal(written.run.attempt, null);
});

test('formats large counts and sub-minute durations in the summary line', () => {
  const line = summaryLine({
    status: 'ok',
    provider: 'codex',
    model: 'gpt-6-luna',
    effort: null,
    subject: { kind: 'pr', number: 5 },
    tokens: { input: 2_500_000, cachedInput: 999, cacheWrite: 0, output: 0, reasoning: 0 },
    turns: 1,
    durationMs: 9_400,
    costUsd: null,
  });
  assert.equal(
    line,
    'AI telemetry · codex gpt-6-luna (effort default) · PR #5 · 2.50M in / 999 cached / 0 out · 1 turn · 9s · cost not reported',
  );
});
