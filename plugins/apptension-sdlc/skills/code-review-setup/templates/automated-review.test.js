const test = require('node:test');
const assert = require('node:assert/strict');
const {
  validateReview,
  loadReview,
  changedLinesFromFiles,
  countAutomatedReviews,
  postReview,
  resolveAddressedThreads,
  criteriaComment,
  linkedIssues,
  upsertCriteriaComment,
  publishCriteria,
  CRITERIA_MARKER,
} = require('./automated-review.%%EXT%%');

const sha = 'a'.repeat(40);

test('counts no automated reviews when review history is empty', () => {
  assert.equal(countAutomatedReviews([]), 0);
});

test('counts three automated reviews from review history', () => {
  assert.equal(countAutomatedReviews([
    { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:00:00Z' },
    { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:01:00Z' },
    { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:02:00Z' },
  ]), 3);
});

test('does not count pending automated reviews', () => {
  assert.equal(countAutomatedReviews([
    { user: { login: 'github-actions[bot]' }, submitted_at: null },
    { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:00:00Z' },
  ]), 1);
});

test('does not count human reviews', () => {
  assert.equal(countAutomatedReviews([
    { user: { login: 'octocat' } },
    { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:00:00Z' },
  ]), 1);
});

test('does not count malformed review entries', () => {
  assert.equal(countAutomatedReviews([
    null,
    {},
    { user: null },
    { user: {} },
    { user: { login: 'octocat' } },
  ]), 0);
  assert.equal(countAutomatedReviews(null), 0);
});

test('keeps unique findings on changed new-side lines', () => {
  const result = validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [{ path: 'src/a.ts', line: 4, body: 'Handle the null value.', severity: null }] },
    headSha: sha,
    changedLines: new Map([['src/a.ts', new Set([4])]]),
    noFindingsSummary: 'No issues found',
  });
  assert.deepEqual(result, { comments: [{ path: 'src/a.ts', line: 4, body: 'Handle the null value.' }], body: null, addressedCommentIds: [] });
});

test('preserves a useful later-round summary when no current inline findings survive', () => {
  const result = validateReview({
    review: {
      head_sha: sha,
      outcome: 'reviewed',
      summary: 'The earlier finding at src/a.ts:4 was addressed by the null guard.',
      addressed_comment_ids: [4021],
      findings: [],
    },
    headSha: sha,
    changedLines: new Map(),
    noFindingsSummary: 'No issues found',
  });

  assert.deepEqual(result, {
    comments: [],
    body: 'The earlier finding at src/a.ts:4 was addressed by the null guard.',
    addressedCommentIds: [4021],
  });
});

test('deduplicates addressed comment ids', () => {
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: 'Two earlier findings are addressed.', addressed_comment_ids: [7, 8, 7], findings: [] },
    headSha: sha,
    changedLines: new Map(),
  }).addressedCommentIds, [7, 8]);
});

test('rejects malformed addressed comment ids', () => {
  const base = { head_sha: sha, outcome: 'reviewed', summary: null, findings: [] };
  assert.throws(() => validateReview({ review: { ...base }, headSha: sha, changedLines: new Map() }), /addressed_comment_ids.*required/);
  assert.throws(() => validateReview({ review: { ...base, addressed_comment_ids: 'none' }, headSha: sha, changedLines: new Map() }), /addressed_comment_ids must be an array/);
  for (const id of [0, -1, 2.5, '7', null]) {
    assert.throws(() => validateReview({ review: { ...base, addressed_comment_ids: [id] }, headSha: sha, changedLines: new Map() }), /addressed comment id must be a positive integer/);
  }
  assert.throws(() => validateReview({
    review: { ...base, addressed_comment_ids: Array.from({ length: 51 }, (_, index) => index + 1) },
    headSha: sha,
    changedLines: new Map(),
  }), /at most 50 items/);
});

test('supplies the shared verdict when a review reports no findings', () => {
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [] },
    headSha: sha,
    changedLines: new Map(),
    noFindingsSummary: 'No issues found',
  }), { comments: [], body: 'No issues found', addressedCommentIds: [] });
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: '  ', addressed_comment_ids: [], findings: [] },
    headSha: sha,
    changedLines: new Map(),
    noFindingsSummary: 'No issues found',
  }), { comments: [], body: 'No issues found', addressedCommentIds: [] });
});

test('rejects stale, malformed, and unknown-key output', () => {
  assert.throws(() => validateReview({ review: { head_sha: 'b'.repeat(40), outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [] }, headSha: sha, changedLines: new Map() }), /stale PR head SHA/);
  assert.throws(() => validateReview({ review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: 'no' }, headSha: sha, changedLines: new Map() }), /findings/);
  assert.throws(() => validateReview({ review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [], extra: true }, headSha: sha, changedLines: new Map() }), /unknown key/);
  assert.throws(() => validateReview({ review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [{ path: 'a', line: 0, body: 'x', severity: null }] }, headSha: sha, changedLines: new Map() }), /positive integer/);
  assert.throws(() => validateReview({ review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [{ path: 'a', line: 1, body: 'x', severity: 'urgent' }] }, headSha: sha, changedLines: new Map() }), /severity/);
  assert.throws(() => validateReview({ review: { head_sha: sha, summary: 'Review could not be completed.', addressed_comment_ids: [], findings: [] }, headSha: sha, changedLines: new Map() }), /outcome.*required/);
  assert.throws(() => validateReview({ review: { head_sha: sha, outcome: 'reviewed', addressed_comment_ids: [], findings: [] }, headSha: sha, changedLines: new Map() }), /summary.*required/);
  assert.throws(() => validateReview({ review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [{ path: 'a', line: 1, body: 'x' }] }, headSha: sha, changedLines: new Map() }), /severity.*required/);
});

test('rejects more findings than one GitHub review can publish', () => {
  const findings = Array.from({ length: 51 }, (_, index) => ({
    path: 'src/a.ts', line: index + 1, body: `Finding ${index + 1}`, severity: null,
  }));
  assert.throws(() => validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings },
    headSha: sha,
    changedLines: new Map([['src/a.ts', new Set(findings.map(({ line }) => line))]]),
  }), /at most 50 items/);
});

test('fails closed when a provider could not complete the review', () => {
  for (const noFindingsSummary of [null, 'No issues found']) {
    assert.throws(() => validateReview({
      review: {
        head_sha: null,
        outcome: 'failed',
        summary: 'PR data was unavailable.',
        addressed_comment_ids: [],
        findings: [],
      },
      headSha: sha,
      changedLines: new Map(),
      noFindingsSummary,
    }), /Automated review failed: PR data was unavailable\./);
  }
  assert.throws(() => validateReview({
    review: { head_sha: null, outcome: 'failed', summary: null, addressed_comment_ids: [], findings: [] },
    headSha: sha,
    changedLines: new Map(),
  }), /must explain/);
  assert.throws(() => validateReview({
    review: {
      head_sha: null,
      outcome: 'failed',
      summary: 'Partial review only.',
      addressed_comment_ids: [],
      findings: [{ path: 'src/a.ts', line: 1, body: 'Untrusted partial finding.', severity: null }],
    },
    headSha: sha,
    changedLines: new Map([['src/a.ts', new Set([1])]]),
  }), /cannot include findings/);
});

test('accepts an intentional skip without publishing a no-findings verdict', () => {
  assert.deepEqual(validateReview({
    review: {
      head_sha: sha,
      outcome: 'skipped',
      summary: 'This commit was already reviewed.',
      addressed_comment_ids: [],
      findings: [],
    },
    headSha: sha,
    changedLines: new Map(),
    noFindingsSummary: 'No issues found',
  }), { comments: [], body: null, addressedCommentIds: [] });
  assert.throws(() => validateReview({
    review: { head_sha: sha, outcome: 'skipped', summary: null, addressed_comment_ids: [], findings: [] },
    headSha: sha,
    changedLines: new Map(),
  }), /must explain/);
});

test('rejects a skip that also confirms addressed comments', () => {
  assert.throws(() => validateReview({
    review: {
      head_sha: sha,
      outcome: 'skipped',
      summary: 'This commit was already reviewed.',
      addressed_comment_ids: [4021],
      findings: [],
    },
    headSha: sha,
    changedLines: new Map(),
  }), /skipped review cannot confirm addressed comments/);
});

test('rejects whitespace-only finding bodies and accepts nullable optional values', () => {
  assert.throws(() => validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [{ path: 'src/a.ts', line: 1, body: ' \n\t ', severity: null }] },
    headSha: sha,
    changedLines: new Map(),
  }), /body/);
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [] },
    headSha: sha,
    changedLines: new Map(),
  }), { comments: [], body: null, addressedCommentIds: [] });
});

test('deduplicates findings and filters a duplicate summary', () => {
  const files = [{ filename: 'src/a.ts', patch: '@@ -2,2 +2,3 @@\n old\n-line deleted\n+new\n+another\n' }];
  const changed = changedLinesFromFiles(files);
  assert.deepEqual([...changed.get('src/a.ts')], [2, 3, 4]);
  const review = { head_sha: sha, outcome: 'reviewed', summary: 'Handle null.', addressed_comment_ids: [], findings: [
    { path: 'src/a.ts', line: 3, body: 'Handle null.', severity: null },
    { path: 'src/a.ts', line: 3, body: 'Handle null.', severity: null },
  ] };
  assert.deepEqual(validateReview({ review, headSha: sha, changedLines: changed }), {
    comments: [{ path: 'src/a.ts', line: 3, body: 'Handle null.' }], body: null, addressedCommentIds: [],
  });
});

test('does not treat a no-newline marker as a changed line', () => {
  const changed = changedLinesFromFiles([{ filename: 'src/a.ts', patch: '@@ -1 +1 @@\n-old\n+new\n\\ No newline at end of file\n' }]);
  assert.deepEqual([...changed.get('src/a.ts')], [1]);
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [{ path: 'src/a.ts', line: 2, body: 'Not in the diff.', severity: null }] },
    headSha: sha,
    changedLines: changed,
  }), { comments: [], body: 'Findings outside the diff:\n\n**`src/a.ts:2`**\nNot in the diff.', addressedCommentIds: [] });
});

test('treats deleted hunk content beginning with two dashes as deletion', () => {
  const changed = changedLinesFromFiles([{
    filename: 'query.sql',
    patch: '@@ -1,3 +1,3 @@\n--- removed SQL comment\n unchanged\n+replacement\n trailing\n',
  }]);
  assert.deepEqual([...changed.get('query.sql')], [1, 2, 3]);
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [
      { path: 'query.sql', line: 2, body: 'Check the replacement.', severity: 'warning' },
      { path: 'query.sql', line: 4, body: 'This line does not exist.', severity: null },
    ] },
    headSha: sha,
    changedLines: changed,
  }), {
    comments: [{ path: 'query.sql', line: 2, body: 'Check the replacement.' }],
    body: 'Findings outside the diff:\n\n**`query.sql:4`**\nThis line does not exist.',
    addressedCommentIds: [],
  });
});

test('loads JSON and posts inline or summary-only reviews against the reviewed commit', async () => {
  assert.deepEqual(loadReview(JSON.stringify({ head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [] })), { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [] });
  assert.throws(() => loadReview('{bad'), /JSON/);
  const calls = [];
  const github = { paginate: async () => [], rest: { pulls: {
    get: async (input) => { calls.push(['get', input]); return { data: { head: { sha } } }; },
    createReview: async (input) => calls.push(['createReview', input]),
  } } };
  assert.equal(await postReview({ github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha, comments: [{ path: 'a', line: 2, body: 'Fix it' }], body: null }), true);
  assert.equal(await postReview({ github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha, comments: [], body: 'summary' }), true);
  assert.deepEqual(calls, [
    ['get', { owner: 'o', repo: 'r', pull_number: 7 }],
    ['createReview', { owner: 'o', repo: 'r', pull_number: 7, commit_id: sha, event: 'COMMENT', body: '', comments: [{ path: 'a', line: 2, side: 'RIGHT', body: 'Fix it' }] }],
    ['get', { owner: 'o', repo: 'r', pull_number: 7 }],
    ['createReview', { owner: 'o', repo: 'r', pull_number: 7, commit_id: sha, event: 'COMMENT', body: 'summary', comments: [] }],
  ]);
});

test('reports no post when there is nothing to publish', async () => {
  const github = { rest: { pulls: { get: async () => assert.fail('an empty review reaches no API call') } } };
  assert.equal(await postReview({ github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha, comments: [], body: null }), false);
});

test('refuses to post when the live PR head differs from the event or reviewed head', async () => {
  for (const heads of [
    { eventHeadSha: 'b'.repeat(40), reviewedHeadSha: sha },
    { eventHeadSha: sha, reviewedHeadSha: 'b'.repeat(40) },
  ]) {
    let posted = false;
    const github = { rest: { pulls: {
      get: async () => ({ data: { head: { sha } } }),
      createReview: async () => { posted = true; },
    } } };
    await assert.rejects(postReview({
      github, owner: 'o', repo: 'r', pullNumber: 7, ...heads,
      comments: [{ path: 'a', line: 2, body: 'Fix it' }], body: null,
    }), /stale PR head SHA/);
    assert.equal(posted, false);
  }
});

test('does not post another review for a commit already reviewed by Actions', async () => {
  let posted = false;
  const github = { paginate: async () => [{ user: { login: 'github-actions[bot]' }, commit_id: sha }], rest: { pulls: {
    get: async () => ({ data: { head: { sha } } }),
    listReviews: async () => assert.fail('paginate supplies existing reviews'),
    createReview: async () => { posted = true; },
  } } };
  assert.equal(await postReview({
    github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha,
    comments: [{ path: 'a', line: 2, body: 'Fix it' }], body: null,
  }), false);
  assert.equal(posted, false);
});

function threeCompletedRounds() {
  const calls = { posted: false };
  const github = {
    paginate: async () => [
      { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:00:00Z' },
      { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:01:00Z' },
      { user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:02:00Z' },
    ],
    rest: { pulls: {
      get: async () => ({ data: { head: { sha } } }),
      createReview: async () => { calls.posted = true; },
    } },
  };
  return { github, calls };
}

test('does not post after three completed automated reviews by default', async () => {
  const { github, calls } = threeCompletedRounds();
  assert.equal(await postReview({
    github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha,
    comments: [{ path: 'a', line: 2, body: 'Fix it' }], body: null,
  }), false);
  assert.equal(calls.posted, false);
});

test('honors a raised review round cap', async () => {
  const { github, calls } = threeCompletedRounds();
  await postReview({
    github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha,
    comments: [{ path: 'a', line: 2, body: 'Fix it' }], body: null, maxRounds: 4,
  });
  assert.equal(calls.posted, true);
});

test('rejects an invalid review round cap', async () => {
  for (const maxRounds of [0, -1, 2.5, Number.NaN, '3']) {
    const { github, calls } = threeCompletedRounds();
    await assert.rejects(postReview({
      github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha,
      comments: [{ path: 'a', line: 2, body: 'Fix it' }], body: null, maxRounds,
    }), /positive integer/);
    assert.equal(calls.posted, false);
  }
});

test('ignores malformed review entries during duplicate suppression', async () => {
  let posted = false;
  const github = {
    paginate: async () => [null, { user: { login: 'octocat' } }],
    rest: { pulls: {
      get: async () => ({ data: { head: { sha } } }),
      createReview: async () => { posted = true; },
    } },
  };
  await postReview({
    github, owner: 'o', repo: 'r', pullNumber: 7, eventHeadSha: sha, reviewedHeadSha: sha,
    comments: [{ path: 'a', line: 2, body: 'Fix it' }], body: null,
  });
  assert.equal(posted, true);
});


const OUR_REVIEW_ID = 900;
const ourReviews = [
  { id: OUR_REVIEW_ID, user: { login: 'github-actions[bot]' }, submitted_at: '2026-08-18T10:00:00Z' },
];

function botThread(threadId, commentId, overrides = {}) {
  return {
    id: threadId,
    isResolved: false,
    path: 'src/a.ts',
    line: 4,
    originalLine: null,
    comments: { nodes: [{ databaseId: commentId, author: { login: 'github-actions[bot]' }, pullRequestReview: { databaseId: OUR_REVIEW_ID } }] },
    ...overrides,
  };
}

function rootedIn(threadId, commentId, { login, reviewId }) {
  return botThread(threadId, commentId, {
    comments: { nodes: [{ databaseId: commentId, author: { login }, pullRequestReview: reviewId == null ? null : { databaseId: reviewId } }] },
  });
}

function reviewThreadApi(pages, { reviews = ourReviews, threadError = null, resolveError = null } = {}) {
  const calls = { cursors: [], resolved: [] };
  const github = {
    paginate: async () => reviews,
    rest: { pulls: { listReviews: 'listReviews' } },
    graphql: async (query, params) => {
      if (query.includes('resolveReviewThread')) {
        calls.resolved.push(params.threadId);
        if (resolveError) throw new Error(resolveError);
        return { resolveReviewThread: { thread: { id: params.threadId, isResolved: true } } };
      }
      if (threadError) throw new Error(threadError);
      calls.cursors.push(params.cursor ?? null);
      const index = calls.cursors.length - 1;
      const hasNextPage = index + 1 < pages.length;
      return { repository: { pullRequest: { reviewThreads: {
        pageInfo: { hasNextPage, endCursor: hasNextPage ? `cursor-${index}` : null },
        nodes: pages[index] || [],
      } } } };
    },
  };
  return { github, calls };
}

async function withWarnings(run) {
  const warnings = [];
  const original = console.warn;
  console.warn = (message) => warnings.push(String(message));
  try {
    return { result: await run(), warnings };
  } finally {
    console.warn = original;
  }
}

test('resolves an unresolved thread the round confirmed addressed', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021)]]);
  const resolved = await resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  });
  assert.deepEqual(resolved, [4021]);
  assert.deepEqual(calls.resolved, ['THREAD_1']);
});

test('reads every page of review threads', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 1)], [botThread('THREAD_2', 2)]]);
  assert.deepEqual(await resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [2], comments: [],
  }), [2]);
  assert.deepEqual(calls.cursors, [null, 'cursor-0']);
  assert.deepEqual(calls.resolved, ['THREAD_2']);
});

test('reaches no API at all when the round confirmed nothing addressed', async () => {
  const github = { graphql: async () => assert.fail('an empty id list must not query threads') };
  for (const addressedCommentIds of [[], undefined]) {
    assert.deepEqual(await resolveAddressedThreads({ github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds }), []);
  }
});

test('skips a comment id that roots no thread on this pull request', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021)]]);
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [9999], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.deepEqual(calls.resolved, []);
  assert.match(warnings.join('\n'), /9999.*roots no review thread/);
});

test('skips a reply comment id, which roots no thread of its own', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021)]]);
  const { warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4022], comments: [],
  }));
  assert.deepEqual(calls.resolved, []);
  assert.match(warnings.join('\n'), /4022.*roots no review thread/);
});

test('skips a thread a human opened', async () => {
  const { github, calls } = reviewThreadApi([[rootedIn('THREAD_1', 4021, { login: 'octocat', reviewId: 901 })]]);
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.deepEqual(calls.resolved, []);
  assert.match(warnings.join('\n'), /4021.*by octocat rather than in a review this workflow submitted/);
});

// github-actions[bot] is the login of every workflow using GITHUB_TOKEN, so
// the login alone would let a round resolve an unrelated workflow's thread.
test('skips a thread rooted in another workflow posting as the same bot', async () => {
  const { github, calls } = reviewThreadApi([[rootedIn('THREAD_1', 4021, { login: 'github-actions[bot]', reviewId: 777 })]]);
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.deepEqual(calls.resolved, []);
  assert.match(warnings.join('\n'), /4021.*rather than in a review this workflow submitted/);
});

test('skips a thread rooted in a comment attached to no review', async () => {
  const { github, calls } = reviewThreadApi([[rootedIn('THREAD_1', 4021, { login: 'github-actions[bot]', reviewId: null })]]);
  assert.deepEqual((await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }))).result, []);
  assert.deepEqual(calls.resolved, []);
});

test('skips a thread rooted in a pending bot review', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021)]], {
    reviews: [{ id: OUR_REVIEW_ID, user: { login: 'github-actions[bot]' }, submitted_at: null }],
  });
  assert.deepEqual((await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }))).result, []);
  assert.deepEqual(calls.resolved, []);
});

test('skips a thread that is already resolved', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021, { isResolved: true })]]);
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.deepEqual(calls.resolved, []);
  assert.deepEqual(warnings, []);
});

test('keeps a thread open when this round re-filed a finding at its line', async () => {
  for (const thread of [
    botThread('THREAD_1', 4021),
    botThread('THREAD_1', 4021, { line: null, originalLine: 4 }),
  ]) {
    const { github, calls } = reviewThreadApi([[thread]]);
    const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
      github,
      owner: 'o',
      repo: 'r',
      pullNumber: 7,
      addressedCommentIds: [4021],
      comments: [{ path: 'src/a.ts', line: 4, body: 'Still unguarded.' }],
    }));
    assert.deepEqual(result, []);
    assert.deepEqual(calls.resolved, []);
    assert.match(warnings.join('\n'), /re-filed a finding at src\/a\.ts:4/);
  }
});

test('resolves a thread whose line this round did not re-file', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021)]]);
  assert.deepEqual(await resolveAddressedThreads({
    github,
    owner: 'o',
    repo: 'r',
    pullNumber: 7,
    addressedCommentIds: [4021],
    comments: [{ path: 'src/a.ts', line: 9, body: 'A different line.' }, { path: 'src/b.ts', line: 4, body: 'A different file.' }],
  }), [4021]);
  assert.deepEqual(calls.resolved, ['THREAD_1']);
});

test('resolves each confirmed thread once', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021), botThread('THREAD_2', 4022, { line: 9 })]]);
  assert.deepEqual(await resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021, 4022, 4021], comments: [],
  }), [4021, 4022]);
  assert.deepEqual(calls.resolved, ['THREAD_1', 'THREAD_2']);
});

test('tolerates a thread page the API could not return', async () => {
  const { github, calls } = reviewThreadApi([]);
  github.graphql = async () => ({ repository: null });
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.deepEqual(calls.resolved, []);
  assert.match(warnings.join('\n'), /4021.*roots no review thread/);
});

// The review is already published when this runs, so a GraphQL failure must
// not fail post-review and the aggregate check with it.
test('resolves nothing when reading the threads fails', async () => {
  const { github, calls } = reviewThreadApi([[botThread('THREAD_1', 4021)]], { threadError: 'API rate limit exceeded' });
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.deepEqual(calls.resolved, []);
  assert.match(warnings.join('\n'), /reading the review threads.*#7 failed.*API rate limit exceeded/);
});

test('resolves nothing when listing the reviews fails', async () => {
  const { github } = reviewThreadApi([[botThread('THREAD_1', 4021)]]);
  github.paginate = async () => { throw new Error('Bad credentials'); };
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.match(warnings.join('\n'), /reading the review threads.*Bad credentials/);
});

test('keeps going when one thread refuses to resolve', async () => {
  const { github, calls } = reviewThreadApi(
    [[botThread('THREAD_1', 4021), botThread('THREAD_2', 4022, { line: 9 })]],
    { resolveError: 'Resource not accessible by integration' },
  );
  const { result, warnings } = await withWarnings(() => resolveAddressedThreads({
    github, owner: 'o', repo: 'r', pullNumber: 7, addressedCommentIds: [4021, 4022], comments: [],
  }));
  assert.deepEqual(result, []);
  assert.deepEqual(calls.resolved, ['THREAD_1', 'THREAD_2'], 'a refused thread must not stop the ones after it');
  assert.match(warnings.join('\n'), /4021: resolving its thread failed.*Resource not accessible/);
  assert.match(warnings.join('\n'), /4022: resolving its thread failed/);
});

test('collects a context line inside a hunk as commentable', () => {
  const changed = changedLinesFromFiles([{
    filename: 'src/a.ts',
    patch: '@@ -1,3 +1,4 @@\n try {\n   run();\n+  guard();\n }\n',
  }]);
  assert.deepEqual([...changed.get('src/a.ts')].sort((a, b) => a - b), [1, 2, 3, 4]);
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [
      { path: 'src/a.ts', line: 2, body: 'The guard belongs above this call.', severity: 'warning' },
    ] },
    headSha: sha,
    changedLines: changed,
  }), {
    comments: [{ path: 'src/a.ts', line: 2, body: 'The guard belongs above this call.' }],
    body: null,
    addressedCommentIds: [],
  });
});

test('skips a finding outside every hunk and publishes the rest', () => {
  const changed = changedLinesFromFiles([{ filename: 'src/a.ts', patch: '@@ -1 +1,2 @@\n keep\n+added\n' }]);
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: 'Two problems.', addressed_comment_ids: [], findings: [
      { path: 'src/a.ts', line: 2, body: 'Handle null.', severity: null },
      { path: 'src/a.ts', line: 99, body: 'Outside the diff.', severity: null },
      { path: 'missing.ts', line: 1, body: 'File not in the diff.', severity: null },
    ] },
    headSha: sha,
    changedLines: changed,
    noFindingsSummary: 'No issues found',
  }), {
    comments: [{ path: 'src/a.ts', line: 2, body: 'Handle null.' }],
    body: 'Two problems.\n\nFindings outside the diff:\n\n**`src/a.ts:99`**\nOutside the diff.\n\n**`missing.ts:1`**\nFile not in the diff.',
    addressedCommentIds: [],
  });
});

test('reports skipped findings when none of them survive', () => {
  assert.deepEqual(validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [
      { path: 'missing.ts', line: 1, body: 'Outside the diff.', severity: null },
    ] },
    headSha: sha,
    changedLines: new Map(),
    noFindingsSummary: 'No issues found',
  }), {
    comments: [],
    body: 'Findings outside the diff:\n\n**`missing.ts:1`**\nOutside the diff.',
    addressedCommentIds: [],
  });
});

test('cuts a long note about findings outside the diff at 60,000 characters', () => {
  // One finding body is capped at 10,000 characters, so it takes seven to pass the cap.
  const findings = Array.from({ length: 7 }, (_, i) => ({ path: `missing-${i}.ts`, line: 1, body: String(i).repeat(10000), severity: null }));
  const { body } = validateReview({
    review: { head_sha: sha, outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings },
    headSha: sha,
    changedLines: new Map(),
  });
  assert.equal(body.length, 60000 + '\n\n[truncated]'.length);
  assert.ok(body.startsWith('Findings outside the diff:\n\n**`missing-0.ts:1`**\n0000'));
  assert.ok(body.endsWith('\n\n[truncated]'));
});

test('accepts a head SHA the provider returned in upper case', () => {
  assert.deepEqual(validateReview({
    review: { head_sha: sha.toUpperCase(), outcome: 'reviewed', summary: null, addressed_comment_ids: [], findings: [] },
    headSha: sha,
    changedLines: new Map(),
    noFindingsSummary: 'No issues found',
  }), { comments: [], body: 'No issues found', addressedCommentIds: [] });
});

const criterion = (overrides = {}) => ({ issue: 479, criterion: 'Posts one comment', status: 'evidenced', evidence: ['src/a.js'], note: null, ...overrides });
const renderCriteria = (criteria, { linkedIssues = [479], untrustedIssues = [], changedFiles = ['src/a.js', 'docs/x.md'] } = {}) =>
  criteriaComment({ criteria, linkedIssues, untrustedIssues, changedFiles, headSha: sha });

test('criteria comment starts with the marker and says it is advisory', () => {
  const body = renderCriteria([criterion()]);
  assert.ok(body.startsWith(`${CRITERIA_MARKER}\n**Acceptance criteria check** · advisory, never blocks this pull request`));
  assert.match(body, /Checked at `aaaaaaa` against #479\./);
});

test('criteria comment skips with a reason when no issue is linked', () => {
  const body = renderCriteria([criterion()], { linkedIssues: [] });
  assert.match(body, /Skipped: this pull request links no issue\. Add `Closes #N` to the body to check its acceptance criteria\./);
  assert.doesNotMatch(body, /\| Issue \|/);
});

test('criteria comment renders an evidenced criterion with its changed path', () => {
  assert.match(renderCriteria([criterion()]), /\| #479 \| Posts one comment \| Evidenced \| `src\/a\.js` \|/);
});

test('criteria comment downgrades evidence that names only unchanged paths', () => {
  const body = renderCriteria([criterion({ evidence: ['src/old.js'] })]);
  assert.match(body, /\| Not evidenced \| Named `src\/old\.js`, which this pull request does not change\. \|/);
});

test('criteria comment downgrades an evidenced criterion that names no path', () => {
  assert.match(renderCriteria([criterion({ evidence: [] })]), /\| Not evidenced \| Named no changed file\. \|/);
});

test('criteria comment keeps a not-evidenced note', () => {
  assert.match(renderCriteria([criterion({ status: 'not_evidenced', evidence: [], note: 'No test covers the skip' })]), /\| Not evidenced \| No test covers the skip \|/);
});

test('criteria comment accepts a ./ prefixed changed path', () => {
  assert.match(renderCriteria([criterion({ evidence: ['./docs/x.md'] })]), /\| Evidenced \| `docs\/x\.md` \|/);
});

test('criteria comment drops and counts entries for unlinked issues', () => {
  const body = renderCriteria([criterion(), criterion({ issue: 12 })]);
  assert.doesNotMatch(body, /\| #12 \|/);
  assert.match(body, /Dropped 1 entry for an issue this pull request does not link\./);
});

test('criteria comment drops and counts malformed entries without throwing', () => {
  const body = renderCriteria([criterion(), null, 'x', { issue: 479 }, criterion({ status: 'maybe' }), criterion({ evidence: 'src/a.js' })]);
  assert.match(body, /Dropped 5 malformed entries\./);
  assert.match(body, /\| #479 \| Posts one comment \|/);
});

test('criteria comment survives a missing criteria list', () => {
  const body = renderCriteria(undefined);
  assert.match(body, /The review output carried no readable criteria list\./);
  assert.doesNotMatch(body, /No criteria came back/, 'a missing list says nothing about any one issue');
});

test('criteria comment says when no criteria came back for a linked issue', () => {
  // Neutral on purpose: a failed issue read in the provider job also ends here,
  // and the publisher cannot tell it from an issue without criteria.
  assert.match(renderCriteria([], { linkedIssues: [479, 480] }), /No criteria came back for #479\.[\s\S]*No criteria came back for #480\./);
});

test('criteria comment names an issue it did not read because of its author', () => {
  const body = renderCriteria([criterion()], { untrustedIssues: [12] });
  assert.match(body, /\| #479 \| Posts one comment \|/);
  assert.match(body, /Skipped #12: the check reads only issues opened by an owner, member or collaborator of this repository\./);
});

test('criteria comment checks nothing when every linked issue has an outside author', () => {
  const body = renderCriteria([], { linkedIssues: [], untrustedIssues: [12] });
  assert.match(body, /Skipped #12: the check reads only issues opened by an owner, member or collaborator/);
  assert.doesNotMatch(body, /links no issue|Checked at|No criteria came back/);
});

test('criteria comment escapes table breakers and HTML comments', () => {
  const body = renderCriteria([criterion({ criterion: 'a | b\nc <!-- hide', note: 'x' })]);
  assert.match(body, /\| a \\\| b c &lt;!-- hide \|/);
  assert.equal(body.split(CRITERIA_MARKER).length, 2, 'only the leading marker survives');
});

test('criteria comment keeps a pipe the model already escaped inside its cell', () => {
  const body = renderCriteria([criterion({ criterion: 'a \\| b', note: 'x' })]);
  assert.match(body, /\| a \\\\\\\| b \|/, 'an odd backslash run before the pipe keeps it inside the cell');
});

test('criteria comment truncates a body over the comment limit', () => {
  const big = Array.from({ length: 50 }, (_, i) => criterion({ criterion: `c${i} ${'x'.repeat(990)}`, evidence: Array(10).fill('src/a.js'), note: 'n'.repeat(1000) }));
  const body = renderCriteria(big);
  assert.ok(body.length <= 65536);
  assert.match(body, /Truncated to fit GitHub's comment limit\.$/);
});

function criteriaApi({ nodes = [], pages = [nodes], comments = [], graphqlError = null, writeError = null } = {}) {
  const calls = { created: [], updated: [], cursors: [] };
  const github = {
    graphql: async (query, params) => {
      if (graphqlError) throw new Error(graphqlError);
      calls.cursors.push(params.cursor ?? null);
      const index = calls.cursors.length - 1;
      const hasNextPage = index + 1 < pages.length;
      return { repository: { pullRequest: { closingIssuesReferences: {
        pageInfo: { hasNextPage, endCursor: hasNextPage ? `cursor-${index}` : null },
        nodes: pages[index] || [],
      } } } };
    },
    paginate: async () => comments,
    rest: { issues: {
      listComments: 'listComments',
      createComment: async (args) => { if (writeError) throw new Error(writeError); calls.created.push(args); },
      updateComment: async (args) => { if (writeError) throw new Error(writeError); calls.updated.push(args); },
    } },
  };
  return { github, calls };
}

test('linked issues keep only this repository, ignoring case, and split them by author', async () => {
  const { github } = criteriaApi({ nodes: [
    { number: 479, authorAssociation: 'MEMBER', repository: { nameWithOwner: 'Acme/Widgets' } },
    { number: 480, authorAssociation: 'OWNER', repository: { nameWithOwner: 'acme/widgets' } },
    { number: 481, authorAssociation: 'COLLABORATOR', repository: { nameWithOwner: 'acme/widgets' } },
    { number: 12, authorAssociation: 'CONTRIBUTOR', repository: { nameWithOwner: 'acme/widgets' } },
    { number: 5, authorAssociation: 'MEMBER', repository: { nameWithOwner: 'other-org/other-repo' } },
    { number: 393, authorAssociation: 'NONE', author: { __typename: 'Bot', login: 'claude' }, repository: { nameWithOwner: 'acme/widgets' } },
    { number: 13, authorAssociation: 'NONE', author: { __typename: 'User', login: 'claude' }, repository: { nameWithOwner: 'acme/widgets' } },
    { number: 14, authorAssociation: 'NONE', author: { __typename: 'Bot', login: 'renovate' }, repository: { nameWithOwner: 'acme/widgets' } },
  ] });
  assert.deepEqual(await linkedIssues({ github, owner: 'acme', repo: 'widgets', pullNumber: 7 }), { checked: [393, 479, 480, 481], untrusted: [12, 13, 14] });
});

test('publish criteria names an outside-authored issue instead of checking it', async () => {
  const { github, calls } = criteriaApi({ nodes: [{ number: 12, authorAssociation: 'NONE', repository: { nameWithOwner: 'o/r' } }] });
  assert.equal(await publishCriteria({ github, owner: 'o', repo: 'r', pullNumber: 7, headSha: sha, criteria: [], changedFiles: [] }), true);
  assert.match(calls.created[0].body, /Skipped #12: the check reads only issues opened by an owner, member or collaborator/);
});

test('linked issues read every page of closing references', async () => {
  const issue = (number) => ({ number, authorAssociation: 'MEMBER', repository: { nameWithOwner: 'o/r' } });
  const { github, calls } = criteriaApi({ pages: [[issue(1), issue(2)], [issue(30)], [issue(31)]] });
  assert.deepEqual(await linkedIssues({ github, owner: 'o', repo: 'r', pullNumber: 7 }), { checked: [1, 2, 30, 31], untrusted: [] });
  assert.deepEqual(calls.cursors, [null, 'cursor-0', 'cursor-1']);
});

test('upsert creates the criteria comment when none exists', async () => {
  const { github, calls } = criteriaApi({ comments: [{ id: 1, user: { login: 'octocat' }, body: 'hi' }] });
  assert.equal(await upsertCriteriaComment({ github, owner: 'o', repo: 'r', pullNumber: 7, body: `${CRITERIA_MARKER}\nnew` }), 'created');
  assert.deepEqual(calls.created, [{ owner: 'o', repo: 'r', issue_number: 7, body: `${CRITERIA_MARKER}\nnew` }]);
});

test('upsert updates the bot comment carrying the marker', async () => {
  const { github, calls } = criteriaApi({ comments: [{ id: 9, user: { login: 'github-actions[bot]' }, body: `${CRITERIA_MARKER}\nold` }] });
  assert.equal(await upsertCriteriaComment({ github, owner: 'o', repo: 'r', pullNumber: 7, body: `${CRITERIA_MARKER}\nnew` }), 'updated');
  assert.deepEqual(calls.updated, [{ owner: 'o', repo: 'r', comment_id: 9, body: `${CRITERIA_MARKER}\nnew` }]);
});

test('upsert leaves a human comment carrying the marker alone', async () => {
  const { github, calls } = criteriaApi({ comments: [{ id: 3, user: { login: 'octocat' }, body: `${CRITERIA_MARKER}\nfake` }] });
  assert.equal(await upsertCriteriaComment({ github, owner: 'o', repo: 'r', pullNumber: 7, body: `${CRITERIA_MARKER}\nnew` }), 'created');
  assert.equal(calls.updated.length, 0);
});

test('publish criteria warns and returns false when reading linked issues fails', async () => {
  const { github, calls } = criteriaApi({ graphqlError: 'boom' });
  const { result, warnings } = await withWarnings(() => publishCriteria({ github, owner: 'o', repo: 'r', pullNumber: 7, headSha: sha, criteria: [], changedFiles: [] }));
  assert.equal(result, false);
  assert.match(warnings.join('\n'), /criteria check.*boom/i);
  assert.equal(calls.created.length, 0);
});

test('publish criteria warns and returns false when the comment write fails', async () => {
  const { github } = criteriaApi({ writeError: 'denied' });
  const { result, warnings } = await withWarnings(() => publishCriteria({ github, owner: 'o', repo: 'r', pullNumber: 7, headSha: sha, criteria: [], changedFiles: [] }));
  assert.equal(result, false);
  assert.match(warnings.join('\n'), /denied/);
});

test('publish criteria posts the skip comment for a pull request with no linked issue', async () => {
  const { github, calls } = criteriaApi();
  assert.equal(await publishCriteria({ github, owner: 'o', repo: 'r', pullNumber: 7, headSha: sha, criteria: [], changedFiles: [] }), true);
  assert.match(calls.created[0].body, /Skipped: this pull request links no issue/);
});

test('validates a review that carries criteria and one that does not', () => {
  const base = { head_sha: sha, outcome: 'reviewed', findings: [], addressed_comment_ids: [], summary: null };
  assert.doesNotThrow(() => validateReview({ review: base, headSha: sha, changedLines: new Map() }));
  assert.doesNotThrow(() => validateReview({ review: { ...base, criteria: 'garbage' }, headSha: sha, changedLines: new Map() }));
});
