import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseReport, runSpecs } from './run-specs.mjs';
import { pageText, parseReadFailureArgs, readFailure } from './read-failure.mjs';

const SCRIPT = fileURLToPath(new URL('./read-failure.mjs', import.meta.url));
const SPEC = 'e2e/specs/a.spec.ts';
const TRUNCATION_SUFFIX = '\n… [truncated]';

function failingTest(message, projectName = 'chromium') {
  return {
    projectName,
    status: 'unexpected',
    results: [{ status: 'failed', retry: 0, errors: [{ message }] }],
  };
}

function reportWith(...tests) {
  return {
    suites: [
      {
        title: SPEC,
        file: SPEC,
        specs: [],
        suites: [{ title: 'checkout', specs: tests.map((t, i) => ({ title: `case ${i}`, file: SPEC, line: 3 + i, tests: [t] })) }],
      },
    ],
  };
}

function writeReport(report) {
  const dir = mkdtempSync(join(tmpdir(), 'read-failure-test-'));
  const path = join(dir, 'report.json');
  writeFileSync(path, JSON.stringify(report));
  return path;
}

// Runs a printed `next` command the way an agent would: through a shell, from
// a directory unrelated to the script or the report.
function runPrinted(command) {
  const elsewhere = mkdtempSync(join(tmpdir(), 'read-failure-cwd-'));
  return JSON.parse(execFileSync('sh', ['-c', command], { cwd: elsewhere, encoding: 'utf8' }));
}

function readAll(firstError, next) {
  let message = firstError.slice(0, -TRUNCATION_SUFFIX.length);
  let command = next;
  while (command) {
    const page = runPrinted(command);
    message += page.message;
    command = page.next;
  }
  return message;
}

const entries = [{ specPath: SPEC, runnerPath: SPEC }];
const longMessage = `\u001b[31mExpected\u001b[39m ${'x'.repeat(2500)} then ${'y'.repeat(2600)} end`;
const stripped = `Expected ${'x'.repeat(2500)} then ${'y'.repeat(2600)} end`;

test('a long failure message reports its full length and the command that reads the rest', () => {
  const reportPath = writeReport(reportWith(failingTest(longMessage)));
  const [entry] = parseReport(reportWith(failingTest(longMessage)), entries, { reportPath });
  const [failure] = entry.failures;

  assert.ok(failure.error.endsWith(TRUNCATION_SUFFIX));
  assert.equal(failure.messageChars, stripped.length);
  assert.equal(
    failure.next,
    `node ${SCRIPT} ${reportPath} 0 --offset 2000 --limit 2000`,
  );
});

test('following next from any directory reassembles the stripped message', () => {
  const report = reportWith(failingTest('short one'), failingTest(longMessage));
  const reportPath = writeReport(report);
  const [entry] = parseReport(report, entries, { reportPath });
  const failure = entry.failures.find((f) => f.next);

  assert.match(failure.next, / 1 --offset 2000 --limit 2000$/);
  assert.equal(readAll(failure.error, failure.next), stripped);
});

test('a message that fits carries neither messageChars nor next', () => {
  const report = reportWith(failingTest('boom'));
  const [entry] = parseReport(report, entries, { reportPath: writeReport(report) });

  assert.deepEqual(Object.keys(entry.failures[0]).sort(), ['error', 'location', 'projects', 'title']);
});

test('without a report path a cut message still reports messageChars, with no next', () => {
  const [entry] = parseReport(reportWith(failingTest(longMessage)), entries);

  assert.equal(entry.failures[0].messageChars, stripped.length);
  assert.equal(entry.failures[0].next, undefined);
});

test('read-failure prints one page with the failure title and the next page command', () => {
  const reportPath = writeReport(reportWith(failingTest(longMessage)));
  const page = runPrinted(`node ${SCRIPT} ${reportPath} 0 --offset 100 --limit 50`);

  assert.deepEqual(page, {
    index: 0,
    title: 'checkout › case 0',
    messageChars: stripped.length,
    offset: 100,
    returned: 50,
    message: stripped.slice(100, 150),
    next: `node ${SCRIPT} ${reportPath} 0 --offset 150 --limit 50`,
  });
});

test('read-failure defaults to the first 2000 characters, and --limit 0 returns the rest at once', () => {
  const reportPath = writeReport(reportWith(failingTest(longMessage)));

  const first = runPrinted(`node ${SCRIPT} ${reportPath} 0`);
  assert.equal(first.offset, 0);
  assert.equal(first.message, stripped.slice(0, 2000));

  const rest = runPrinted(`node ${SCRIPT} ${reportPath} 0 --offset 2000 --limit 0`);
  assert.equal(rest.message, stripped.slice(2000));
  assert.equal(rest.next, null);
});

test('an offset past the end returns nothing and no next', () => {
  const reportPath = writeReport(reportWith(failingTest('boom')));
  const page = runPrinted(`node ${SCRIPT} ${reportPath} 0 --offset 99`);

  assert.equal(page.messageChars, 4);
  assert.equal(page.returned, 0);
  assert.equal(page.message, '');
  assert.equal(page.next, null);
});

test('a page boundary never splits a surrogate pair', () => {
  const message = `${'a'.repeat(1999)}😀${'b'.repeat(2500)}`;
  const report = reportWith(failingTest(message));
  const reportPath = writeReport(report);
  const [entry] = parseReport(report, entries, { reportPath });
  const failure = entry.failures[0];

  assert.match(failure.next, / --offset 1999 --limit 2000$/);
  assert.equal(readAll(failure.error, failure.next), message);

  const page = runPrinted(`node ${SCRIPT} ${reportPath} 0 --offset 2000 --limit 1`);
  assert.equal(page.offset, 1999);
  assert.equal(page.message, '😀');
});

test('an index out of range exits non-zero naming the failure count', () => {
  const reportPath = writeReport(reportWith(failingTest('boom')));
  const result = spawnSync('node', [SCRIPT, reportPath, '1'], { encoding: 'utf8' });

  assert.equal(result.status, 1);
  assert.equal(result.stdout, '');
  assert.match(result.stderr, /index 1 is out of range: the report has 1 failure/);
});

test('a malformed argument exits 2 with the usage', () => {
  const reportPath = writeReport(reportWith(failingTest('boom')));
  for (const args of [[reportPath], [reportPath, '-1'], [reportPath, '0', '--offset', '-1'], [reportPath, '0', '--limit', '1.5'], [reportPath, '0', '--bogus', '1']]) {
    const result = spawnSync('node', [SCRIPT, ...args], { encoding: 'utf8' });
    assert.equal(result.status, 2, args.join(' '));
    assert.match(result.stderr, /Usage: read-failure\.mjs <report\.json> <index>/);
  }
});

test('an unreadable report exits 1', () => {
  const result = spawnSync('node', [SCRIPT, join(tmpdir(), 'no-such-dir-xyz', 'report.json'), '0'], { encoding: 'utf8' });

  assert.equal(result.status, 1);
  assert.match(result.stderr, /cannot read the report/);
});

test('a path with a space is quoted so the printed command still runs', () => {
  const dir = join(mkdtempSync(join(tmpdir(), 'read-failure-')), 'with space');
  mkdirSync(dir);
  const reportPath = join(dir, 'report.json');
  const report = reportWith(failingTest(longMessage));
  writeFileSync(reportPath, JSON.stringify(report));
  const [entry] = parseReport(report, entries, { reportPath });

  assert.ok(entry.failures[0].next.includes(`'${reportPath}'`));
  assert.equal(readAll(entry.failures[0].error, entry.failures[0].next), stripped);
});

test('parseReadFailureArgs takes whole numbers only, with 2000 and 0 as the defaults', () => {
  assert.deepEqual(parseReadFailureArgs(['r.json', '3']), {
    reportPath: 'r.json',
    index: 3,
    offset: 0,
    limit: 2000,
    reportError: false,
  });
  assert.deepEqual(parseReadFailureArgs(['r.json', '0', '--limit', '0', '--offset', '7']), {
    reportPath: 'r.json',
    index: 0,
    offset: 7,
    limit: 0,
    reportError: false,
  });
  for (const args of [[], ['r.json'], ['r.json', 'x'], ['r.json', '0', '--offset'], ['r.json', '0', '--limit', '-2']]) {
    assert.equal(parseReadFailureArgs(args), null, args.join(' '));
  }
});

test('readFailure counts only tests that recorded an error, in report order', () => {
  const passing = { status: 'expected', results: [{ status: 'passed', errors: [] }] };
  const report = reportWith(passing, failingTest('first'), failingTest('second'));

  assert.equal(readFailure(report, '/r.json', 1).message, 'second');
  assert.equal(readFailure(report, '/r.json', 1).title, 'checkout › case 2');
  assert.throws(() => readFailure(report, '/r.json', 2), /index 2 is out of range: the report has 2 failures/);
});

test('pageText never returns an empty page while text remains', () => {
  assert.deepEqual(pageText('😀x', 0, 1), { offset: 0, returned: 2, message: '😀' });
  assert.deepEqual(pageText('😀x', 1, 1), { offset: 0, returned: 2, message: '😀' });
  assert.deepEqual(pageText('abc', 1, 0), { offset: 1, returned: 2, message: 'bc' });
});

function playwrightRepo() {
  const dir = mkdtempSync(join(tmpdir(), 'read-failure-repo-'));
  const files = {
    'package.json': JSON.stringify({ devDependencies: { '@playwright/test': '^1.50.0' } }),
    'package-lock.json': '{}',
    [SPEC]: '// a',
  };
  for (const [path, content] of Object.entries(files)) {
    mkdirSync(dirname(join(dir, path)), { recursive: true });
    writeFileSync(join(dir, path), content);
  }
  return dir;
}

function fakeRun(report) {
  const seen = {};
  const run = (_command, _args, options) => {
    seen.reportPath = options.env.PLAYWRIGHT_JSON_OUTPUT_NAME;
    writeFileSync(seen.reportPath, JSON.stringify(report));
    return { stderr: '' };
  };
  return { run, seen };
}

test('runSpecs keeps the JSON report when a failure points into it', () => {
  const dir = playwrightRepo();
  const { run, seen } = fakeRun(reportWith(failingTest(longMessage)));

  const result = runSpecs(dir, [SPEC], { run });
  const failure = result.results[0].failures[0];

  assert.ok(existsSync(seen.reportPath));
  assert.ok(failure.next.includes(seen.reportPath));
  assert.equal(readAll(failure.error, failure.next), stripped);
  rmSync(dirname(seen.reportPath), { recursive: true, force: true });
  rmSync(dir, { recursive: true, force: true });
});

test('runSpecs still removes the JSON report when nothing points into it', () => {
  const dir = playwrightRepo();
  const { run, seen } = fakeRun(reportWith(failingTest('boom')));

  runSpecs(dir, [SPEC], { run });

  assert.equal(existsSync(seen.reportPath), false);
  rmSync(dir, { recursive: true, force: true });
});

// A config or file-load error lands in the report's top-level `errors`, with no
// test to hang it on, and every spec comes back not-run.
function reportWithErrors(...messages) {
  return { suites: [], errors: messages.map((message) => ({ message })) };
}

test('read-failure --report-error pages a top-level report error', () => {
  const path = writeReport(reportWithErrors('short one', longMessage));

  const page = JSON.parse(
    execFileSync('node', [SCRIPT, path, '1', '--report-error', '--limit', '0'], { encoding: 'utf8' }),
  );

  assert.equal(page.index, 1);
  assert.equal(page.title, null);
  assert.equal(page.messageChars, stripped.length);
  assert.equal(page.message, stripped);
  assert.equal(page.next, null);
});

test('read-failure --report-error out of range names the report error count', () => {
  const path = writeReport(reportWithErrors('only one'));

  const result = spawnSync('node', [SCRIPT, path, '3', '--report-error'], { encoding: 'utf8' });

  assert.equal(result.status, 1);
  assert.match(result.stderr, /the report has 1 report error\b/);
});

test('parseReadFailureArgs takes --report-error as a flag anywhere after the index', () => {
  assert.deepEqual(parseReadFailureArgs(['r.json', '0', '--report-error', '--offset', '5']), {
    reportPath: 'r.json',
    index: 0,
    offset: 5,
    limit: 2000,
    reportError: true,
  });
  assert.equal(parseReadFailureArgs(['r.json', '0', '--offset', '5']).reportError, false);
});

test('runSpecs pages a cut report error and keeps the report for it', () => {
  const dir = playwrightRepo();
  const { run, seen } = fakeRun(reportWithErrors('short one', longMessage));

  const result = runSpecs(dir, [SPEC], { run });

  assert.equal(result.reportErrors.length, 2);
  assert.equal(result.reportErrors[0], 'short one');
  assert.deepEqual(
    result.reportErrorPages.map(({ index, messageChars }) => ({ index, messageChars })),
    [{ index: 1, messageChars: stripped.length }],
  );
  assert.ok(existsSync(seen.reportPath));
  assert.equal(readAll(result.reportErrors[1], result.reportErrorPages[0].next), stripped);
  rmSync(dirname(seen.reportPath), { recursive: true, force: true });
  rmSync(dir, { recursive: true, force: true });
});

test('runSpecs removes the report when every report error fits', () => {
  const dir = playwrightRepo();
  const { run, seen } = fakeRun(reportWithErrors('short one'));

  const result = runSpecs(dir, [SPEC], { run });

  assert.deepEqual(result.reportErrors, ['short one']);
  assert.deepEqual(result.reportErrorPages, []);
  assert.equal(existsSync(seen.reportPath), false);
  rmSync(dir, { recursive: true, force: true });
});
