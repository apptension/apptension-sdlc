'use strict';

// Records what one AI run in CI used: tokens, turns, duration and, when the
// provider reports it, cost. A provider job runs this after its model step and
// uploads the JSON it writes as the `ai-telemetry` artifact; the metrics read
// those artifacts back to price AI work per merged pull request.
//
// Tokens are normalised so every provider prices the same way: `input` is
// uncached input, `cachedInput` is input read from the prompt cache,
// `cacheWrite` is input written to it (Claude only), and `output` includes
// reasoning tokens, which `reasoning` repeats for reference.
//
// The script never fails its step: when the provider wrote nothing it can
// read, it records the run as unavailable with the reason.

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const SCHEMA = 1;
const DEFAULT_OUT = path.join('ai-telemetry', 'ai-telemetry.json');
const CLAUDE_FALLBACK_FILE = 'claude-execution-output.json';

function count(value) {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : 0;
}

function emptyTokens() {
  return { input: 0, cachedInput: 0, cacheWrite: 0, output: 0, reasoning: 0 };
}

function parseJson(text, what) {
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(`${what} is not JSON`);
  }
}

// claude-code-action's execution file: the SDK's messages, the last of type
// `result` carrying the run's usage, turns, duration and cost.
function parseClaudeExecution(text) {
  const data = parseJson(text, 'the Claude execution file');
  const messages = Array.isArray(data) ? data : Array.isArray(data && data.messages) ? data.messages : [];
  const result = [...messages].reverse().find((message) => message && message.type === 'result');
  if (!result) throw new Error('the Claude execution file has no result message');
  const usage = result.usage || {};
  return {
    model: mainModel(result.modelUsage),
    tokens: {
      input: count(usage.input_tokens),
      cachedInput: count(usage.cache_read_input_tokens),
      cacheWrite: count(usage.cache_creation_input_tokens),
      output: count(usage.output_tokens),
      reasoning: 0,
    },
    turns: count(result.num_turns),
    durationMs: count(result.duration_ms),
    costUsd: typeof result.total_cost_usd === 'number' && Number.isFinite(result.total_cost_usd)
      ? result.total_cost_usd
      : null,
  };
}

// The model that wrote the most output, so a small helper model never names the run.
function mainModel(modelUsage) {
  if (!modelUsage || typeof modelUsage !== 'object') return null;
  let best = null;
  for (const [name, usage] of Object.entries(modelUsage)) {
    const output = count(usage && usage.outputTokens);
    if (!best || output > best.output) best = { name, output };
  }
  return best ? best.name : null;
}

// A Codex session rollout: one JSON event per line. Each model request ends in
// a `token_count` event whose `total_token_usage` is the running total, so the
// last one is the run's. OpenAI counts cached input inside `input_tokens`.
function parseCodexRollout(text) {
  let model = null;
  let total = null;
  let requests = 0;
  let first = null;
  let last = null;
  for (const line of String(text || '').split('\n')) {
    if (!line.trim()) continue;
    let event;
    try {
      event = JSON.parse(line);
    } catch {
      continue;
    }
    const time = Date.parse(event && event.timestamp);
    if (Number.isFinite(time)) {
      if (first === null) first = time;
      last = time;
    }
    const payload = (event && event.payload) || {};
    if (event.type === 'turn_context' && typeof payload.model === 'string') model = payload.model;
    if (event.type === 'event_msg' && payload.type === 'token_count' && payload.info && payload.info.total_token_usage) {
      total = payload.info.total_token_usage;
      requests += 1;
    }
  }
  if (!total) throw new Error('the Codex rollout has no token count');
  const cached = count(total.cached_input_tokens);
  return {
    model,
    tokens: {
      input: Math.max(0, count(total.input_tokens) - cached),
      cachedInput: cached,
      cacheWrite: 0,
      output: count(total.output_tokens),
      reasoning: count(total.reasoning_output_tokens),
    },
    turns: requests,
    durationMs: first === null ? 0 : last - first,
    costUsd: null,
  };
}

// The newest `sessions/**/rollout-*.jsonl` under a Codex home. A runner is a
// fresh machine, so the newest is this job's run.
function findCodexRollout(home) {
  const root = path.join(home, 'sessions');
  let newest = null;
  const walk = (dir) => {
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.isFile() && /^rollout-.*\.jsonl$/.test(entry.name)) {
        const mtime = fs.statSync(full).mtimeMs;
        if (!newest || mtime > newest.mtime) newest = { file: full, mtime };
      }
    }
  };
  walk(root);
  return newest ? newest.file : null;
}

function measure(env) {
  const provider = env.AI_TELEMETRY_PROVIDER;
  if (provider === 'claude') {
    const file = env.AI_TELEMETRY_EXECUTION_FILE
      || (env.RUNNER_TEMP ? path.join(env.RUNNER_TEMP, CLAUDE_FALLBACK_FILE) : '');
    if (!file) throw new Error('the Claude step named no execution file');
    if (!fs.existsSync(file)) throw new Error(`the Claude execution file ${file} does not exist`);
    return parseClaudeExecution(fs.readFileSync(file, 'utf8'));
  }
  if (provider === 'codex') {
    const home = env.CODEX_HOME || path.join(os.homedir(), '.codex');
    const file = findCodexRollout(home);
    if (!file) throw new Error(`no Codex session rollout under ${path.join(home, 'sessions')}`);
    return parseCodexRollout(fs.readFileSync(file, 'utf8'));
  }
  throw new Error(`unknown provider '${provider || ''}'`);
}

function positiveInt(value) {
  return /^[1-9][0-9]*$/.test(String(value || '')) ? Number(value) : null;
}

function buildRecord(env, now, measured, reason) {
  return {
    schema: SCHEMA,
    workflow: env.AI_TELEMETRY_WORKFLOW || null,
    provider: env.AI_TELEMETRY_PROVIDER || null,
    model: (measured && measured.model) || env.AI_TELEMETRY_MODEL || null,
    configuredModel: env.AI_TELEMETRY_MODEL || null,
    effort: env.AI_TELEMETRY_EFFORT || null,
    subject: { kind: env.AI_TELEMETRY_SUBJECT || null, number: positiveInt(env.AI_TELEMETRY_NUMBER) },
    run: {
      id: env.GITHUB_RUN_ID || null,
      attempt: positiveInt(env.GITHUB_RUN_ATTEMPT),
      headSha: env.AI_TELEMETRY_HEAD_SHA || null,
    },
    status: measured ? 'ok' : 'unavailable',
    reason: measured ? null : reason,
    tokens: measured ? measured.tokens : emptyTokens(),
    turns: measured ? measured.turns : 0,
    durationMs: measured ? measured.durationMs : 0,
    costUsd: measured ? measured.costUsd : null,
    recordedAt: now.toISOString(),
  };
}

function formatCount(value) {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}k`;
  return String(value);
}

function formatDuration(ms) {
  const seconds = Math.round(ms / 1000);
  return seconds >= 60 ? `${Math.floor(seconds / 60)}m ${seconds % 60}s` : `${seconds}s`;
}

function subjectLabel(subject) {
  const number = subject && subject.number ? `#${subject.number}` : '#?';
  return subject && subject.kind === 'issue' ? `issue ${number}` : `PR ${number}`;
}

function summaryLine(rec) {
  if (rec.status !== 'ok') {
    return `AI telemetry · unavailable · ${subjectLabel(rec.subject)} · ${rec.reason}`;
  }
  const t = rec.tokens;
  const cost = rec.costUsd === null ? 'cost not reported' : `$${rec.costUsd.toFixed(4)}`;
  return [
    'AI telemetry',
    `${rec.provider} ${rec.model} (effort ${rec.effort || 'default'})`,
    subjectLabel(rec.subject),
    `${formatCount(t.input)} in / ${formatCount(t.cachedInput)} cached / ${formatCount(t.output)} out`,
    `${rec.turns} ${rec.turns === 1 ? 'turn' : 'turns'}`,
    formatDuration(rec.durationMs),
    cost,
  ].join(' · ');
}

// Measures the run, writes the record and appends the summary line. Returns the record.
function record(env = process.env, now = new Date()) {
  let measured = null;
  let reason = null;
  try {
    measured = measure(env);
  } catch (err) {
    reason = err.message;
  }
  const rec = buildRecord(env, now, measured, reason);
  const out = env.AI_TELEMETRY_OUT || DEFAULT_OUT;
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, `${JSON.stringify(rec, null, 2)}\n`);
  const line = summaryLine(rec);
  if (env.GITHUB_STEP_SUMMARY) fs.appendFileSync(env.GITHUB_STEP_SUMMARY, `${line}\n`);
  return rec;
}

module.exports = {
  parseClaudeExecution,
  parseCodexRollout,
  findCodexRollout,
  summaryLine,
  record,
};

if (require.main === module) {
  try {
    console.log(summaryLine(record()));
  } catch (err) {
    console.log(`::warning::AI telemetry was not recorded: ${err.message}`);
  }
}
