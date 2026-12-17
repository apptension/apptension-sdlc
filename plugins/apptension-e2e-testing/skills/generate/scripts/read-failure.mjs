import { readFileSync, realpathSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// Pages one failure message out of the JSON report Playwright wrote for a
// run-specs.mjs run: a test's first error, or with --report-error one of the
// report's top-level errors (a config or file-load error no test owns). run-specs cuts each message at ERROR_LIMIT characters and,
// when it cuts, prints the command for the next page; this script is that
// command. It reads the report with run-specs's own failure ordering and ANSI
// stripping, so offsets line up with the cut message run-specs printed.
// Characters are UTF-16 code units, as JavaScript string length counts them.

export const ERROR_LIMIT = 2000;

// eslint-disable-next-line no-control-regex -- ESC opens every ANSI colour code
const ANSI_PATTERN = /\u001b\[[0-9;]*m/g;

export function stripAnsi(message) {
  return message.replace(ANSI_PATTERN, '');
}

const SCRIPT_PATH = fileURLToPath(import.meta.url);
const USAGE = 'Usage: read-failure.mjs <report.json> <index> [--report-error] [--offset <chars>] [--limit <chars>]';

// Playwright nests one `suites` level per describe block, and a nested spec may
// omit `file` — so the enclosing suite's file is carried down. The describe
// titles are carried down too: a describe loop registers same-titled tests on
// one line, and only that path tells them apart. The top-level suite is the
// file itself, so its title is not part of the path.
function collectSpecs(suite, out, inheritedFile, describePath) {
  const file = suite.file ?? inheritedFile;
  for (const spec of suite.specs ?? []) out.push({ ...spec, file: spec.file ?? file, describePath });
  for (const child of suite.suites ?? []) collectSpecs(child, out, file, [...describePath, child.title]);
}

export function flattenSpecs(jsonReport) {
  const out = [];
  for (const suite of jsonReport.suites ?? []) collectSpecs(suite, out, undefined, []);
  return out;
}

// Playwright's own ' › ' join, so the title reads as the list reporter prints it.
export function failureTitle(spec) {
  return [...(spec.describePath ?? []), spec.title].join(' › ');
}

// For a flaky test the last attempt passed, so the error lives on an earlier
// one — scan for the first attempt that actually recorded an error.
export function firstErrorMessage(results) {
  const withError = results.find((result) => (result.errors ?? []).length > 0);
  return withError?.errors?.[0]?.message || null;
}

// Every test in the report that recorded an error, in report order. A
// failure's index is its position here, which is what run-specs prints.
export function listFailures(jsonReport) {
  const failures = [];
  for (const spec of flattenSpecs(jsonReport)) {
    for (const test of spec.tests ?? []) {
      const message = firstErrorMessage(test.results ?? []);
      if (message) failures.push({ test, title: failureTitle(spec), message: stripAnsi(message) });
    }
  }
  return failures;
}

// The report's top-level error messages, in report order, ANSI-stripped. A
// report error's index is its position here, which is what run-specs prints.
export function listReportErrors(jsonReport) {
  return (jsonReport.errors ?? [])
    .map((entry) => entry?.message)
    .filter((message) => typeof message === 'string' && message.length > 0)
    .map((message) => ({ title: null, message: stripAnsi(message) }));
}

function isLowSurrogate(text, index) {
  const code = text.charCodeAt(index);
  return code >= 0xdc00 && code <= 0xdfff;
}

// Rounds an index inside a surrogate pair down to the pair's start, so no page
// ever carries half a character.
function charBoundary(text, index) {
  if (index <= 0 || index >= text.length) return Math.max(0, Math.min(index, text.length));
  return isLowSurrogate(text, index) ? index - 1 : index;
}

// One page of `text`: `limit` 0 is everything from `offset` on. Both ends are
// rounded down to a character boundary; a page that would round to nothing
// while text remains takes the one whole character instead, so following
// `next` always moves forward.
export function pageText(text, offset, limit) {
  const start = charBoundary(text, offset);
  let end = limit === 0 ? text.length : charBoundary(text, Math.min(start + limit, text.length));
  if (end === start && start < text.length) end = start + (isLowSurrogate(text, start + 1) ? 2 : 1);
  return { offset: start, returned: end - start, message: text.slice(start, end) };
}

// Leaves a word of safe characters bare and single-quotes anything else, so a
// path with a space still runs when the command is pasted into a shell.
function shellQuote(value) {
  return /^[\w@%+=:,./-]+$/.test(value) ? value : `'${value.replaceAll("'", "'\\''")}'`;
}

export function readFailureCommand(reportPath, index, offset, limit, { reportError = false } = {}) {
  const args = [
    SCRIPT_PATH,
    resolve(reportPath),
    String(index),
    ...(reportError ? ['--report-error'] : []),
    '--offset',
    String(offset),
    '--limit',
    String(limit),
  ];
  return ['node', ...args.map(shellQuote)].join(' ');
}

export function readFailure(jsonReport, reportPath, index, { offset = 0, limit = ERROR_LIMIT, reportError = false } = {}) {
  const failures = reportError ? listReportErrors(jsonReport) : listFailures(jsonReport);
  const failure = failures[index];
  if (!failure) {
    const kind = reportError ? 'report error' : 'failure';
    const noun = failures.length === 1 ? kind : `${kind}s`;
    throw new RangeError(`index ${index} is out of range: the report has ${failures.length} ${noun}`);
  }
  const page = pageText(failure.message, offset, limit);
  const end = page.offset + page.returned;
  return {
    index,
    title: failure.title,
    messageChars: failure.message.length,
    ...page,
    next: end < failure.message.length ? readFailureCommand(reportPath, index, end, limit, { reportError }) : null,
  };
}

function wholeNumber(raw) {
  return /^\d+$/.test(raw ?? '') ? Number(raw) : null;
}

// Returns the parsed arguments, or null for any malformed input.
export function parseReadFailureArgs(args) {
  const [reportPath, rawIndex, ...rest] = args;
  const index = wholeNumber(rawIndex);
  if (!reportPath || index === null) return null;
  const options = { offset: 0, limit: ERROR_LIMIT, reportError: false };
  for (let i = 0; i < rest.length; i += 2) {
    if (rest[i] === '--report-error') {
      options.reportError = true;
      i -= 1;
      continue;
    }
    const name = { '--offset': 'offset', '--limit': 'limit' }[rest[i]];
    const value = wholeNumber(rest[i + 1]);
    if (!name || value === null) return null;
    options[name] = value;
  }
  return { reportPath, index, ...options };
}

function fail(code, message) {
  process.stderr.write(`read-failure: ${message}\n`);
  process.exitCode = code;
}

function main(args) {
  const parsed = parseReadFailureArgs(args);
  if (!parsed) return fail(2, USAGE);
  let jsonReport;
  try {
    jsonReport = JSON.parse(readFileSync(parsed.reportPath, 'utf8'));
  } catch (err) {
    return fail(1, `cannot read the report at ${parsed.reportPath}: ${err.message}`);
  }
  try {
    const page = readFailure(jsonReport, parsed.reportPath, parsed.index, parsed);
    process.stdout.write(`${JSON.stringify(page, null, 2)}\n`);
  } catch (err) {
    return fail(1, err.message);
  }
}

const isMainModule = process.argv[1] && realpathSync(process.argv[1]) === SCRIPT_PATH;
if (isMainModule) main(process.argv.slice(2));
