'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const {
  GATE_CONTEXT,
  DESCRIPTION_LIMIT,
  parseReviewersFromOverlay,
  loadReviewersFromFile,
  isSelfGateEvent,
  isEventRelevant,
  resolvePullNumbers,
  evaluateGate,
  makeWriteAccessChecker,
  evaluateAndPostPull,
  postConfigFailure,
} = require('./external-review-gate.%%EXT%%');

const HEAD = 'a'.repeat(40);
const OLD = 'b'.repeat(40);

test('parseReviewersFromOverlay reads logins with and without checks', () => {
  const yaml = [
    'version: 1',
    'auto_merge:',
    '  criteria_check: off',
    'review:',
    '  reviewers:',
    '    - login: coderabbitai[bot]',
    '      check: CodeRabbit # inline comment',
    '    - login: "cubic-dev-ai[bot]"',
    '',
  ].join('\n');

  const parsed = parseReviewersFromOverlay(yaml);
  assert.equal(parsed.ok, true);
  assert.equal(parsed.error, null);
  assert.deepEqual(parsed.reviewers, [
    { login: 'coderabbitai[bot]', check: 'CodeRabbit' },
    { login: 'cubic-dev-ai[bot]', check: null },
  ]);
});

test('parseReviewersFromOverlay accepts same-indent sequences and ignores non-near-miss unknown keys', () => {
  const yaml = [
    'version: 1',
    'review:',
    '  reviewers:',
    '  - login: coderabbitai[bot]',
    '    metadata:',
    '      check: SpoofedCheck',
    '    inline_list: [primary, secondary]',
    '    inline_map: { mode: strict }',
    '    tags:',
    '      - primary',
    '    check: CodeRabbit',
    '  - login: cubic-dev-ai[bot]',
    '  other_key: ignored',
    '',
  ].join('\n');

  const parsed = parseReviewersFromOverlay(yaml);
  assert.equal(parsed.ok, true);
  assert.deepEqual(parsed.reviewers, [
    { login: 'coderabbitai[bot]', check: 'CodeRabbit' },
    { login: 'cubic-dev-ai[bot]', check: null },
  ]);
});

test('parseReviewersFromOverlay fails closed on missing, empty, duplicate, near-miss, or malformed review config', () => {
  const cases = [
    'version: 1\n',
    'version: 1\nreview:\n  reviewers: []\n',
    'version: 1\nreview: coderabbitai[bot]\n',
    'version: 1\nreview:\n  reviewers:\n    - check: CodeRabbit\n',
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      chekc: CodeRabbit\n',
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      checks: CodeRabbit\n',
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      logn: other\n',
    'version: 1\nreview:\n  reviewers:\n    - login: CodeRabbitAI[bot]\n    - login: coderabbitai[bot]\n',
    'version: 1\nreview:\n  reviewers:\n    - login: " coderabbitai[bot] "\n',
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      check: ""\n',
    'version: 1\n\treview:\n  reviewers: []\n',
    "version: 1\nreview:\n  reviewers:\n    - login: 'a' b 'c'\n",
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      check: [CodeRabbit]\n',
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      check:\n        nested: nope\n',
    'version: 1\nreview:\n  reviewers:\n    - login: a[bot]\nreview:\n  reviewers:\n    - login: b[bot]\n',
    'version: 1\nreview:\n  reviewers:\n    - login: a[bot]\n  reviewers:\n    - login: b[bot]\n',
    // The gate's own status name is reserved: a reviewer cannot report through it.
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      check: Automated Code Review\n',
    "version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      check: 'Automated Code Review'\n",
  ];
  for (const yaml of cases) {
    const parsed = parseReviewersFromOverlay(yaml);
    assert.equal(parsed.ok, false, `expected failure for:\n${yaml}`);
    assert.ok(parsed.error);
  }
});

test('loadReviewersFromFile fails closed when overlay file is missing', () => {
  const missing = path.join(os.tmpdir(), `no-such-overlay-${Date.now()}.yaml`);
  const loaded = loadReviewersFromFile(missing);
  assert.equal(loaded.ok, false);
  assert.match(loaded.error, /Cannot read/);
});

test('isEventRelevant exits cheaply on unrelated check runs and commit statuses', () => {
  const reviewers = [
    { login: 'coderabbitai[bot]', check: 'CodeRabbit' },
    { login: 'cubic-dev-ai[bot]', check: null },
  ];

  assert.equal(
    isEventRelevant({ eventName: 'check_run', payload: { check_run: { name: 'verify' } }, reviewers }).relevant,
    false,
  );
  assert.equal(
    isEventRelevant({ eventName: 'check_run', payload: { check_run: { name: GATE_CONTEXT } }, reviewers }).relevant,
    false,
  );
  assert.equal(
    isEventRelevant({ eventName: 'check_run', payload: { check_run: { name: 'CodeRabbit', app: { slug: 'coderabbitai' } } }, reviewers }).relevant,
    true,
  );
  assert.equal(
    isEventRelevant({ eventName: 'check_run', payload: { check_run: { name: 'CodeRabbit', app: { slug: 'github-actions' } } }, reviewers }).relevant,
    false,
  );
  assert.equal(
    isEventRelevant({ eventName: 'status', payload: { context: 'ci/other' }, reviewers }).relevant,
    false,
  );
  assert.equal(
    isEventRelevant({ eventName: 'status', payload: { context: GATE_CONTEXT }, reviewers }).relevant,
    false,
  );
  assert.equal(
    isEventRelevant({ eventName: 'status', payload: { context: 'CodeRabbit' }, reviewers }).relevant,
    true,
  );
  assert.equal(
    isSelfGateEvent({ eventName: 'status', payload: { context: GATE_CONTEXT } }),
    true,
  );
  assert.equal(
    isSelfGateEvent({ eventName: 'check_run', payload: { check_run: { name: GATE_CONTEXT } } }),
    true,
  );
  assert.equal(
    isSelfGateEvent({ eventName: 'status', payload: { context: 'CodeRabbit' } }),
    false,
  );
  assert.equal(
    isEventRelevant({ eventName: 'pull_request_target', payload: {}, reviewers }).relevant,
    true,
  );
});

test('evaluateGate passes when a reviewer with no check submits a review on head', async () => {
  const reviewers = [
    { login: 'coderabbitai[bot]', check: 'CodeRabbit' },
    { login: 'cubic-dev-ai[bot]', check: null },
  ];

  const verdict = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [
      {
        id: 1,
        commit_id: HEAD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'COMMENTED',
        user: { login: 'cubic-dev-ai[bot]', type: 'Bot' },
      },
    ],
    checkRuns: [
      { id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'neutral' },
    ],
  });

  assert.equal(verdict.state, 'success');
  assert.equal(verdict.reason, 'named-review');
});

test('evaluateGate passes when a reviewer named check concludes strictly success without a review object', async () => {
  const reviewers = [
    { login: 'coderabbitai[bot]', check: 'CodeRabbit' },
    { login: 'cubic-dev-ai[bot]', check: null },
  ];

  const verdict = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [
      { id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'success' },
    ],
  });

  assert.equal(verdict.state, 'success');
  assert.equal(verdict.reason, 'named-check-success');
});

test('evaluateGate rejects spoofed check runs and commit statuses whose app or creator does not match the configured reviewer', async () => {
  const reviewers = [{ login: 'coderabbitai[bot]', check: 'CodeRabbit' }];

  // A pull request adding an Actions job named "CodeRabbit" cannot pass the gate.
  const spoofedRun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [
      { id: 99, name: 'CodeRabbit', app: { slug: 'github-actions' }, status: 'completed', conclusion: 'success' },
    ],
  });
  assert.equal(spoofedRun.state, 'pending');

  // A spoofed check run with a higher id cannot overwrite the real reviewer's skipped run.
  const shadowedRun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [
      { id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' },
      { id: 99, name: 'CodeRabbit', app: { slug: 'github-actions' }, status: 'completed', conclusion: 'success' },
    ],
  });
  assert.equal(shadowedRun.state, 'failure');

  // A commit status posted by another user or with no creator cannot pass the gate.
  const spoofedStatus = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    commitStatuses: [
      { context: 'CodeRabbit', state: 'success', creator: { login: 'attacker' } },
      { context: 'CodeRabbit', state: 'success' },
    ],
  });
  assert.equal(spoofedStatus.state, 'pending');
});

test('evaluateGate passes when a reviewer named commit status is success', async () => {
  const reviewers = [{ login: 'coderabbitai[bot]', check: 'CodeRabbit' }];

  const verdict = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    commitStatuses: [{ context: 'CodeRabbit', state: 'success', creator: { login: 'coderabbitai[bot]' } }],
  });

  assert.equal(verdict.state, 'success');
  assert.equal(verdict.reason, 'named-check-success');

  // A successful commit status passes while an older check run with the same name is still in progress (and vice versa).
  const statusBeatsOlderPendingRun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [
      {
        id: 10,
        name: 'CodeRabbit',
        app: { slug: 'coderabbitai' },
        status: 'in_progress',
        conclusion: null,
        started_at: '2026-01-01T10:00:00Z',
      },
    ],
    commitStatuses: [
      {
        context: 'CodeRabbit',
        state: 'success',
        creator: { login: 'coderabbitai[bot]' },
        updated_at: '2026-01-01T10:05:00Z',
      },
    ],
  });
  assert.equal(statusBeatsOlderPendingRun.state, 'success');
  assert.equal(statusBeatsOlderPendingRun.reason, 'named-check-success');

  const runBeatsOlderPendingStatus = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [
      {
        id: 11,
        name: 'CodeRabbit',
        app: { slug: 'coderabbitai' },
        status: 'completed',
        conclusion: 'success',
        completed_at: '2026-01-01T10:05:00Z',
      },
    ],
    commitStatuses: [
      {
        context: 'CodeRabbit',
        state: 'pending',
        creator: { login: 'coderabbitai[bot]' },
        updated_at: '2026-01-01T10:00:00Z',
      },
    ],
  });
  assert.equal(runBeatsOlderPendingStatus.state, 'success');
  assert.equal(runBeatsOlderPendingStatus.reason, 'named-check-success');
});

test('evaluateGate waits for a rerun that started after the other representation reported success', async () => {
  const reviewers = [{ login: 'coderabbitai[bot]', check: 'CodeRabbit' }];
  const successStatus = {
    context: 'CodeRabbit',
    state: 'success',
    creator: { login: 'coderabbitai[bot]' },
    updated_at: '2026-01-01T10:05:00Z',
  };
  const run = (fields) => ({ id: 12, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, ...fields });

  // A check run started after the status succeeded supersedes it.
  const newerRun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [run({ status: 'in_progress', conclusion: null, started_at: '2026-01-01T10:10:00Z' })],
    commitStatuses: [successStatus],
  });
  assert.equal(newerRun.state, 'pending');
  assert.equal(newerRun.reason, 'waiting-for-review');

  // A status set back to pending after the check run succeeded supersedes it.
  const newerStatus = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [run({ status: 'completed', conclusion: 'success', completed_at: '2026-01-01T10:05:00Z' })],
    commitStatuses: [{ ...successStatus, state: 'pending', updated_at: '2026-01-01T10:10:00Z' }],
  });
  assert.equal(newerStatus.state, 'pending');

  // A running attempt whose start time is missing counts as newer.
  const untimedRun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [run({ status: 'queued', conclusion: null })],
    commitStatuses: [successStatus],
  });
  assert.equal(untimedRun.state, 'pending');

  // Once the rerun concludes, its own result decides with the status.
  const finishedRerun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [run({ status: 'completed', conclusion: 'success', completed_at: '2026-01-01T10:20:00Z' })],
    commitStatuses: [successStatus],
  });
  assert.equal(finishedRerun.state, 'success');

  // A rerun that concludes without success supersedes the older success.
  for (const conclusion of ['failure', 'cancelled', 'neutral', 'skipped']) {
    const failedRerun = await evaluateGate({
      reviewers,
      headSha: HEAD,
      reviews: [],
      checkRuns: [run({ status: 'completed', conclusion, completed_at: '2026-01-01T10:20:00Z' })],
      commitStatuses: [successStatus],
    });
    assert.equal(failedRerun.state, 'failure', `expected failure for a rerun ending ${conclusion}`);
    assert.equal(failedRerun.reason, 'all-checks-non-passing');
  }

  // A success reported after an older failed attempt passes.
  const successAfterFailure = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [run({ status: 'completed', conclusion: 'failure', completed_at: '2026-01-01T10:00:00Z' })],
    commitStatuses: [successStatus],
  });
  assert.equal(successAfterFailure.state, 'success');

  // Two finished signals that cannot be ordered must both pass.
  const unorderedDisagreement = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [run({ status: 'completed', conclusion: 'failure' })],
    commitStatuses: [successStatus],
  });
  assert.equal(unorderedDisagreement.state, 'failure');
  const unorderedAgreement = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [],
    checkRuns: [run({ status: 'completed', conclusion: 'success' })],
    commitStatuses: [successStatus],
  });
  assert.equal(unorderedAgreement.state, 'success');

  // A review on the head still passes while a rerun is in progress.
  const reviewed = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [
      { user: { login: 'coderabbitai[bot]' }, state: 'COMMENTED', commit_id: HEAD, submitted_at: '2026-01-01T10:01:00Z' },
    ],
    checkRuns: [run({ status: 'in_progress', conclusion: null, started_at: '2026-01-01T10:10:00Z' })],
    commitStatuses: [successStatus],
  });
  assert.equal(reviewed.state, 'success');
  assert.equal(reviewed.reason, 'named-review');
});

test('evaluateGate never passes on skipped or neutral checks, and fails only when every reviewer declares a check', async () => {
  const allChecked = [{ login: 'coderabbitai[bot]', check: 'CodeRabbit' }];
  for (const conclusion of ['skipped', 'neutral', 'failure', 'cancelled', 'timed_out', 'action_required']) {
    const verdict = await evaluateGate({
      reviewers: allChecked,
      headSha: HEAD,
      reviews: [],
      checkRuns: [{ id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion }],
    });
    assert.equal(verdict.state, 'failure', `expected failure for ${conclusion}`);
    assert.equal(verdict.reason, 'all-checks-non-passing');
    assert.ok(verdict.description.length <= DESCRIPTION_LIMIT);
  }

  // With a second reviewer that has no check, neutral/skipped on the first keeps gate pending.
  const mixed = [
    { login: 'coderabbitai[bot]', check: 'CodeRabbit' },
    { login: 'cubic-dev-ai[bot]', check: null },
  ];
  for (const conclusion of ['skipped', 'neutral']) {
    const verdict = await evaluateGate({
      reviewers: mixed,
      headSha: HEAD,
      reviews: [],
      checkRuns: [{ id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion }],
    });
    assert.equal(verdict.state, 'pending', `expected pending when unchecked reviewer exists (${conclusion})`);
    assert.equal(verdict.reason, 'waiting-for-review');
  }
});

test('evaluateGate ignores reviews on older head commits so a new push stays gated', async () => {
  const reviewers = [{ login: 'cubic-dev-ai[bot]', check: null }];

  const verdict = await evaluateGate({
    reviewers,
    headSha: HEAD,
    reviews: [
      {
        id: 1,
        commit_id: OLD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'COMMENTED',
        user: { login: 'cubic-dev-ai[bot]', type: 'Bot' },
      },
    ],
  });

  assert.equal(verdict.state, 'pending');
});

test('evaluateGate uses newest check run per name so a re-run overrides an older result', async () => {
  const reviewers = [{ login: 'coderabbitai[bot]', check: 'CodeRabbit' }];

  const pendingRerun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    checkRuns: [
      { id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' },
      { id: 11, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'in_progress', conclusion: null },
    ],
  });
  assert.equal(pendingRerun.state, 'pending');

  const passedRerun = await evaluateGate({
    reviewers,
    headSha: HEAD,
    checkRuns: [
      { id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' },
      { id: 12, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'success' },
    ],
  });
  assert.equal(passedRerun.state, 'success');
});

test('evaluateGate human maintainer fallback requires write access or higher on the exact head commit', async () => {
  const reviewers = [{ login: 'coderabbitai[bot]', check: 'CodeRabbit' }];
  const permissions = {
    maintainer: true,
    readonly: false,
  };
  const hasWriteAccess = async (login) => {
    if (login === 'boom') throw new Error('API 500');
    return Boolean(permissions[login]);
  };

  // Write maintainer APPROVED on head -> passes.
  const ok = await evaluateGate({
    reviewers,
    headSha: HEAD,
    prAuthor: 'dev',
    reviews: [
      {
        id: 1,
        commit_id: HEAD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'APPROVED',
        user: { login: 'maintainer', type: 'User' },
      },
    ],
    checkRuns: [{ id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' }],
    hasWriteAccess,
  });
  assert.equal(ok.state, 'success');
  assert.equal(ok.reason, 'maintainer-approval');

  // Read-only collaborator APPROVED -> does NOT pass.
  const readOnly = await evaluateGate({
    reviewers,
    headSha: HEAD,
    prAuthor: 'dev',
    reviews: [
      {
        id: 1,
        commit_id: HEAD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'APPROVED',
        user: { login: 'readonly', type: 'User' },
      },
    ],
    checkRuns: [{ id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' }],
    hasWriteAccess,
  });
  assert.equal(readOnly.state, 'failure');

  // API error -> fails closed.
  const apiErr = await evaluateGate({
    reviewers,
    headSha: HEAD,
    prAuthor: 'dev',
    reviews: [
      {
        id: 1,
        commit_id: HEAD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'APPROVED',
        user: { login: 'boom', type: 'User' },
      },
    ],
    checkRuns: [{ id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' }],
    hasWriteAccess,
  });
  assert.equal(apiErr.state, 'failure');

  // Bot account APPROVED -> excluded.
  const bot = await evaluateGate({
    reviewers,
    headSha: HEAD,
    prAuthor: 'dev',
    reviews: [
      {
        id: 1,
        commit_id: HEAD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'APPROVED',
        user: { login: 'other-bot[bot]', type: 'Bot' },
      },
    ],
    checkRuns: [{ id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' }],
    hasWriteAccess: async () => true,
  });
  assert.equal(bot.state, 'failure');

  // Dismissed or superseded approval -> does NOT pass.
  const dismissed = await evaluateGate({
    reviewers,
    headSha: HEAD,
    prAuthor: 'dev',
    reviews: [
      {
        id: 1,
        commit_id: HEAD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'APPROVED',
        user: { login: 'maintainer', type: 'User' },
      },
      {
        id: 2,
        commit_id: HEAD,
        submitted_at: '2026-12-14T10:05:00Z',
        state: 'DISMISSED',
        user: { login: 'maintainer', type: 'User' },
      },
    ],
    checkRuns: [{ id: 10, name: 'CodeRabbit', app: { slug: 'coderabbitai' }, status: 'completed', conclusion: 'skipped' }],
    hasWriteAccess,
  });
  assert.equal(dismissed.state, 'failure');

  // Approval on older head -> does NOT pass after new push.
  const staleApproval = await evaluateGate({
    reviewers,
    headSha: HEAD,
    prAuthor: 'dev',
    reviews: [
      {
        id: 1,
        commit_id: OLD,
        submitted_at: '2026-12-14T10:00:00Z',
        state: 'APPROVED',
        user: { login: 'maintainer', type: 'User' },
      },
    ],
    checkRuns: [],
    hasWriteAccess,
  });
  assert.equal(staleApproval.state, 'pending');
});

test('makeWriteAccessChecker checks collaborator permission API and fails closed on errors', async () => {
  const levels = {
    adminUser: 'admin',
    maintainUser: 'maintain',
    writeUser: 'write',
    readUser: 'read',
    noneUser: 'none',
  };
  const github = {
    rest: {
      repos: {
        getCollaboratorPermissionLevel: async ({ username }) => {
          if (username === 'errorUser') throw new Error('HTTP 403');
          return { data: { permission: levels[username] } };
        },
      },
    },
  };
  const check = makeWriteAccessChecker({ github, owner: 'acme', repo: 'app' });
  assert.equal(await check('adminUser'), true);
  assert.equal(await check('maintainUser'), true);
  assert.equal(await check('writeUser'), true);
  assert.equal(await check('readUser'), false);
  assert.equal(await check('noneUser'), false);
  assert.equal(await check('errorUser'), false);
});

test('resolvePullNumbers resolves fork PRs by open-PR head SHA lookup when check_run.pull_requests is empty', async () => {
  const github = {
    paginate: async () => [
      { number: 12, head: { sha: OLD } },
      { number: 19, head: { sha: HEAD } },
    ],
    rest: { pulls: { list: () => {} } },
  };

  const nums = await resolvePullNumbers({
    github,
    owner: 'acme',
    repo: 'app',
    eventName: 'check_run',
    payload: { check_run: { head_sha: HEAD, pull_requests: [] } },
  });
  assert.deepEqual(nums, [19]);

  const noMatch = await resolvePullNumbers({
    github,
    owner: 'acme',
    repo: 'app',
    eventName: 'status',
    payload: { sha: 'c'.repeat(40) },
  });
  assert.deepEqual(noMatch, []);

  const fromPush = await resolvePullNumbers({
    github,
    owner: 'acme',
    repo: 'app',
    eventName: 'push',
    payload: {},
  });
  assert.deepEqual(fromPush, [12, 19]);
});

test('evaluateAndPostPull posts commit status on live open head SHA and skips closed PRs', async () => {
  const posted = [];
  const paginateCalls = [];
  const github = {
    paginate: async (fn, params, mapFn) => {
      paginateCalls.push({ fn, params });
      const res = await fn(params);
      return mapFn ? mapFn(res) : res;
    },
    rest: {
      pulls: {
        get: async ({ pull_number }) => ({
          data: {
            number: pull_number,
            state: pull_number === 7 ? 'open' : 'closed',
            head: { sha: HEAD },
            user: { login: 'dev' },
          },
        }),
        listReviews: () => [
          {
            id: 1,
            commit_id: HEAD,
            submitted_at: '2026-12-14T10:00:00Z',
            state: 'COMMENTED',
            user: { login: 'cubic-dev-ai[bot]', type: 'Bot' },
          },
        ],
      },
      checks: {
        listForRef: () => [],
      },
      repos: {
        getCombinedStatusForRef: async () => ({
          data: { statuses: [{ context: 'CodeRabbit', state: 'success' }] },
        }),
        createCommitStatus: async (params) => {
          posted.push(params);
        },
      },
    },
  };

  const openRes = await evaluateAndPostPull({
    github,
    owner: 'acme',
    repo: 'app',
    pullNumber: 7,
    reviewers: [{ login: 'cubic-dev-ai[bot]', check: null }],
    targetUrl: 'https://github.com/acme/app/actions/runs/1',
  });
  assert.equal(openRes.skipped, false);
  assert.equal(openRes.state, 'success');
  assert.equal(posted.length, 1);
  assert.equal(posted[0].context, GATE_CONTEXT);
  assert.equal(posted[0].sha, HEAD);
  assert.equal(posted[0].state, 'success');
  const statusCall = paginateCalls.find((c) => c.fn === github.rest.repos.getCombinedStatusForRef);
  assert.ok(statusCall, 'expected getCombinedStatusForRef to be paginated');
  assert.equal(statusCall.params.per_page, 100);

  const closedRes = await evaluateAndPostPull({
    github,
    owner: 'acme',
    repo: 'app',
    pullNumber: 8,
    reviewers: [{ login: 'cubic-dev-ai[bot]', check: null }],
    targetUrl: 'https://github.com/acme/app/actions/runs/1',
  });
  assert.equal(closedRes.skipped, true);
  assert.equal(posted.length, 1);
});

test('postConfigFailure posts failure commit status on open pull requests', async () => {
  const posted = [];
  const github = {
    rest: {
      pulls: {
        get: async ({ pull_number }) => ({
          data: { number: pull_number, state: 'open', head: { sha: HEAD } },
        }),
      },
      repos: {
        createCommitStatus: async (params) => {
          posted.push(params);
        },
      },
    },
  };

  await postConfigFailure({
    github,
    owner: 'acme',
    repo: 'app',
    pullNumbers: [7],
    message: 'Overlay review.reviewers is empty.',
    targetUrl: 'https://github.com/acme/app/actions/runs/2',
  });

  assert.equal(posted.length, 1);
  assert.equal(posted[0].context, GATE_CONTEXT);
  assert.equal(posted[0].state, 'failure');
  assert.ok(posted[0].description.length <= DESCRIPTION_LIMIT);
});

test('loadReviewersFromFile reads a real overlay file on disk', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gate-overlay-'));
  const file = path.join(dir, 'overlay.yaml');
  fs.writeFileSync(
    file,
    'version: 1\nreview:\n  reviewers:\n    - login: coderabbitai[bot]\n      check: CodeRabbit\n',
    'utf8',
  );
  const loaded = loadReviewersFromFile(file);
  assert.equal(loaded.ok, true);
  assert.deepEqual(loaded.reviewers, [{ login: 'coderabbitai[bot]', check: 'CodeRabbit' }]);
});
