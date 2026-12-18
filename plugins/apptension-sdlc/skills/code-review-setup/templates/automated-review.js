'use strict';

const SHA = /^[0-9a-f]{40}$/i;
const SEVERITIES = new Set(['critical', 'high', 'medium', 'low', 'error', 'warning', 'notice', 'info']);
const OUTCOMES = new Set(['reviewed', 'skipped', 'failed']);
const LIMITS = { findings: 50, addressed: 50, path: 1000, body: 10000, summary: 20000 };
const MAX_REVIEW_BODY = 60000; // GitHub rejects a review body over 65,536 characters.
const REVIEW_AUTHOR = 'github-actions[bot]';
const CRITERIA_MARKER = '<!-- criteria-check -->';
const CRITERIA_STATUSES = new Set(['evidenced', 'not_evidenced']);
const CRITERIA_BASES = new Set(['changed_files', 'unchanged_files', 'pr_body']);
// GitHub's list of a pull request's files stops here, so a longer diff cannot
// prove that a file stayed out of it.
const CHANGED_FILES_LIMIT = 3000;
// The fetch in each provider job applies the same filter. claude[bot] files
// issues a human approved, and is the one bot the workflow already trusts.
const TRUSTED_AUTHORS = new Set(['OWNER', 'MEMBER', 'COLLABORATOR']);
// GitHub rejects an issue comment longer than this.
const COMMENT_LIMIT = 65536;
const CELL_PATHS = 3;
const PATHS_CUT = "\n\nThe path list is shortened to fit GitHub's comment limit.";

const REVIEW_THREAD_PAGE = `query($owner: String!, $repo: String!, $pullNumber: Int!, $cursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pullNumber) {
      reviewThreads(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id
          isResolved
          path
          line
          originalLine
          comments(first: 1) { nodes { databaseId author { login } pullRequestReview { databaseId } } }
        }
      }
    }
  }
}`;
const RESOLVE_REVIEW_THREAD = `mutation($threadId: ID!) {
  resolveReviewThread(input: { threadId: $threadId }) { thread { id isResolved } }
}`;
const CLOSING_ISSUES_PAGE = `query($owner: String!, $repo: String!, $pullNumber: Int!, $cursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pullNumber) {
      closingIssuesReferences(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes { number authorAssociation author { __typename login } repository { nameWithOwner } }
      }
    }
  }
}`;

function assertKeys(value, allowed, label) {
  for (const key of Object.keys(value)) if (!allowed.has(key)) throw new Error(`${label} has unknown key "${key}".`);
}
function assertRequired(value, required, label) {
  for (const key of required) if (!Object.hasOwn(value, key)) throw new Error(`${label} ${key} is required.`);
}
function stringField(value, name, max, { trim = false } = {}) {
  if (typeof value !== 'string' || value.length === 0 || value.length > max || (trim && value.trim().length === 0)) throw new Error(`${name} must be a non-empty string of at most ${max} characters.`);
}
function validateShape(review) {
  if (!review || typeof review !== 'object' || Array.isArray(review)) throw new Error('Review must be an object.');
  // criteria is optional here: the criteria comment reads it leniently, so a
  // missing or malformed list never stops the review from publishing.
  assertKeys(review, new Set(['head_sha', 'outcome', 'findings', 'addressed_comment_ids', 'summary', 'criteria']), 'Review');
  assertRequired(review, ['head_sha', 'outcome', 'findings', 'addressed_comment_ids', 'summary'], 'Review');
  if (review.head_sha !== null && (typeof review.head_sha !== 'string' || !SHA.test(review.head_sha))) throw new Error('head_sha must be a 40-character hexadecimal SHA or null.');
  if (!OUTCOMES.has(review.outcome)) throw new Error('outcome is invalid.');
  if (!Array.isArray(review.findings)) throw new Error('findings must be an array.');
  if (review.findings.length > LIMITS.findings) throw new Error(`findings must contain at most ${LIMITS.findings} items.`);
  if (!Array.isArray(review.addressed_comment_ids)) throw new Error('addressed_comment_ids must be an array.');
  if (review.addressed_comment_ids.length > LIMITS.addressed) throw new Error(`addressed_comment_ids must contain at most ${LIMITS.addressed} items.`);
  for (const id of review.addressed_comment_ids) if (!Number.isInteger(id) || id <= 0) throw new Error('Each addressed comment id must be a positive integer.');
  if (review.summary !== null) stringField(review.summary, 'summary', LIMITS.summary);
  for (const finding of review.findings) {
    if (!finding || typeof finding !== 'object' || Array.isArray(finding)) throw new Error('Each finding must be an object.');
    assertKeys(finding, new Set(['path', 'line', 'body', 'severity']), 'Finding');
    assertRequired(finding, ['path', 'line', 'body', 'severity'], 'Finding');
    stringField(finding.path, 'path', LIMITS.path);
    if (!Number.isInteger(finding.line) || finding.line <= 0) throw new Error('line must be a positive integer.');
    stringField(finding.body, 'body', LIMITS.body, { trim: true });
    if (finding.severity !== null && !SEVERITIES.has(finding.severity)) throw new Error('severity is invalid.');
  }
}
function validateReview({ review, headSha, changedLines, noFindingsSummary = null }) {
  validateShape(review);
  const modelSummary = review.summary?.trim() || null;
  if (review.outcome === 'failed') {
    if (review.findings.length > 0) throw new Error('A failed review cannot include findings.');
    if (!modelSummary) throw new Error('A failed review must explain why it could not be completed.');
    throw new Error(`Automated review failed: ${modelSummary}`);
  }
  if (typeof headSha !== 'string' || !SHA.test(headSha)) throw new Error('headSha must be a 40-character hexadecimal SHA.');
  if (typeof review.head_sha !== 'string') throw new Error('A reviewed or skipped result requires head_sha.');
  // The output schema advertises [0-9a-fA-F], so a provider may hand back an
  // uppercase SHA that is correct. Compare case-insensitively rather than
  // discarding an otherwise valid review.
  if (review.head_sha.toLowerCase() !== headSha.toLowerCase()) throw new Error('Review output targets a stale PR head SHA.');
  if (!(changedLines instanceof Map)) throw new Error('changedLines must be a Map.');
  if (review.outcome === 'skipped') {
    if (review.findings.length > 0) throw new Error('A skipped review cannot include findings.');
    if (review.addressed_comment_ids.length > 0) throw new Error('A skipped review cannot confirm addressed comments.');
    if (!modelSummary) throw new Error('A skipped review must explain why it was skipped.');
    return { comments: [], body: null, addressedCommentIds: [] };
  }
  // A finding the map does not hold is dropped rather than thrown, because the
  // round is already reviewed by this point and one stray line would otherwise
  // take every other comment down with it. The body carries each dropped
  // finding's location and text, so the author still reads it.
  const seen = new Set(); const comments = []; const skipped = [];
  for (const finding of review.findings) {
    const key = `${finding.path}\u0000${finding.line}\u0000${finding.body}`;
    if (seen.has(key)) continue;
    seen.add(key);
    if (!changedLines.get(finding.path)?.has(finding.line)) {
      skipped.push(finding);
      continue;
    }
    comments.push({ path: finding.path, line: finding.line, body: finding.body });
  }
  const reviewed = comments.length > 0 || skipped.length > 0;
  const summary = reviewed ? modelSummary : (modelSummary || noFindingsSummary);
  const shown = summary && !comments.some(({ body }) => body === summary) ? summary : null;
  const note = skipped.length > 0
    ? ['Findings outside the diff:', ...skipped.map(({ path, line, body }) => `**\`${path}:${line}\`**\n${body}`)].join('\n\n')
    : null;
  const text = [shown, note].filter(Boolean).join('\n\n');
  return {
    comments,
    body: text.length > MAX_REVIEW_BODY ? `${text.slice(0, MAX_REVIEW_BODY)}\n\n[truncated]` : (text || null),
    addressedCommentIds: [...new Set(review.addressed_comment_ids)],
  };
}
function loadReview(input) { try { return typeof input === 'string' ? JSON.parse(input) : input; } catch (error) { throw new Error(`Invalid review JSON: ${error.message}`); } }
function changedLinesFromFiles(files) {
  const changed = new Map();
  for (const file of files || []) {
    if (!file || typeof file.filename !== 'string' || typeof file.patch !== 'string') continue;
    const lines = new Set(); let newLine = 0; let inHunk = false;
    for (const line of file.patch.split('\n')) {
      if (line === '' || line === '\\ No newline at end of file') continue;
      const hunk = line.match(/^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
      if (hunk) { newLine = Number(hunk[1]); inHunk = true; continue; }
      if (!inHunk) continue;
      if (line.startsWith('+')) { lines.add(newLine++); continue; }
      if (line.startsWith('-')) continue;
      // A context line inside a hunk carries a comment on GitHub, so it belongs
      // in the map alongside the added ones.
      if (line.startsWith(' ')) { lines.add(newLine++); }
    }
    changed.set(file.filename, lines);
  }
  return changed;
}
function automatedReviews(reviews, author = REVIEW_AUTHOR) {
  if (!Array.isArray(reviews)) return [];
  return reviews.filter((review) => review?.user?.login === author && review?.submitted_at != null);
}
function countAutomatedReviews(reviews, author = REVIEW_AUTHOR) {
  return automatedReviews(reviews, author).length;
}
async function postReview({ github, owner, repo, pullNumber, eventHeadSha, reviewedHeadSha, comments, body, maxRounds = 3 }) {
  if (!Number.isInteger(maxRounds) || maxRounds <= 0) throw new Error('maxRounds must be a positive integer.');
  if (comments.length === 0 && !body) return false;
  // reviewedHeadSha comes from the provider and may be uppercase; every SHA the
  // hosting API returns is lowercase. Normalise once so the stale-head check,
  // the same-head suppression below, and the posted commit_id all agree.
  const eventSha = typeof eventHeadSha === 'string' ? eventHeadSha.toLowerCase() : eventHeadSha;
  const reviewedSha = typeof reviewedHeadSha === 'string' ? reviewedHeadSha.toLowerCase() : reviewedHeadSha;
  const { data: pull } = await github.rest.pulls.get({ owner, repo, pull_number: pullNumber });
  const pullSha = pull?.head?.sha?.toLowerCase();
  if (pullSha !== eventSha || pullSha !== reviewedSha) throw new Error('Refusing to post review: stale PR head SHA.');
  const reviews = await github.paginate(github.rest.pulls.listReviews, { owner, repo, pull_number: pullNumber, per_page: 100 });
  if (countAutomatedReviews(reviews) >= maxRounds) return false;
  if (reviews.some((review) => review?.user?.login === REVIEW_AUTHOR && review.commit_id?.toLowerCase() === reviewedSha)) return false;
  await github.rest.pulls.createReview({ owner, repo, pull_number: pullNumber, commit_id: reviewedSha, event: 'COMMENT', body: body || '', comments: comments.map(({ path, line, body: commentBody }) => ({ path, line, side: 'RIGHT', body: commentBody })) });
  return true;
}
async function fetchReviewThreads({ github, owner, repo, pullNumber }) {
  const threads = []; let cursor = null;
  for (;;) {
    const page = (await github.graphql(REVIEW_THREAD_PAGE, { owner, repo, pullNumber, cursor }))?.repository?.pullRequest?.reviewThreads;
    if (!page) break;
    for (const thread of page.nodes || []) if (thread?.id) threads.push(thread);
    if (!page.pageInfo?.hasNextPage || !page.pageInfo.endCursor) break;
    cursor = page.pageInfo.endCursor;
  }
  return threads;
}
// Threads keyed by the REST id of the comment rooting each one, carrying
// whether that comment belongs to a review this workflow submitted. The
// review set is the one the round cap already counts, so "our own review"
// has a single definition across the publisher.
async function threadsByRootComment({ github, owner, repo, pullNumber }) {
  const reviews = await github.paginate(github.rest.pulls.listReviews, { owner, repo, pull_number: pullNumber, per_page: 100 });
  const ourReviewIds = new Set(automatedReviews(reviews).map(({ id }) => id).filter((id) => Number.isInteger(id)));
  const roots = new Map();
  for (const thread of await fetchReviewThreads({ github, owner, repo, pullNumber })) {
    const root = thread.comments?.nodes?.[0];
    if (!Number.isInteger(root?.databaseId)) continue;
    roots.set(root.databaseId, {
      thread,
      author: root.author?.login,
      ours: ourReviewIds.has(root.pullRequestReview?.databaseId),
    });
  }
  return roots;
}
// A round names an addressed thread by the REST id of the comment rooting
// it, so nothing in the untrusted output resolves anything by itself. Every
// check runs here, in the only job holding write scope: an invented id roots
// no thread, a thread that does not root in one of this workflow's own
// submitted reviews is refused, and a finding this round re-filed keeps its
// thread open however the prompt was answered. Nothing in here throws: the
// review is already published by this point, so neither a bad id nor a
// GraphQL failure is worth turning post-review red.
async function resolveAddressedThreads({ github, owner, repo, pullNumber, addressedCommentIds, comments = [] }) {
  const ids = [...new Set(addressedCommentIds || [])];
  if (ids.length === 0) return [];
  let roots;
  try {
    roots = await threadsByRootComment({ github, owner, repo, pullNumber });
  } catch (error) {
    console.warn(`Resolving no threads: reading the review threads of pull request #${pullNumber} failed (${error.message}).`);
    return [];
  }
  const refiled = new Set(comments.map(({ path, line }) => `${path} ${line}`));
  const resolved = [];
  for (const id of ids) {
    const entry = roots.get(id);
    if (!entry) { console.warn(`Skipping comment ${id}: it roots no review thread on pull request #${pullNumber}.`); continue; }
    const { thread, author, ours } = entry;
    if (!ours) { console.warn(`Skipping comment ${id}: its thread roots in a comment by ${author || 'an unknown author'} rather than in a review this workflow submitted.`); continue; }
    if (thread.isResolved) continue;
    const refiledLine = [thread.line, thread.originalLine].find((line) => line != null && refiled.has(`${thread.path} ${line}`));
    if (refiledLine != null) { console.warn(`Skipping comment ${id}: this round re-filed a finding at ${thread.path}:${refiledLine}.`); continue; }
    try {
      await github.graphql(RESOLVE_REVIEW_THREAD, { threadId: thread.id });
    } catch (error) {
      console.warn(`Skipping comment ${id}: resolving its thread failed (${error.message}).`);
      continue;
    }
    resolved.push(id);
  }
  return resolved;
}
// Only the issues this repository holds count: the workflow token cannot read
// another repository's issues, so the reviewer never saw their criteria. An
// issue body reaches the same model call that writes the review, so only an
// issue a repository member opened is checked; the rest are named, unread.
function trustedAuthor(node) {
  return TRUSTED_AUTHORS.has(node.authorAssociation) || (node.author?.__typename === 'Bot' && node.author?.login === 'claude');
}
async function linkedIssues({ github, owner, repo, pullNumber }) {
  const nodes = []; let cursor = null;
  for (;;) {
    const page = (await github.graphql(CLOSING_ISSUES_PAGE, { owner, repo, pullNumber, cursor }))?.repository?.pullRequest?.closingIssuesReferences;
    if (!page) break;
    nodes.push(...(page.nodes || []));
    if (!page.pageInfo?.hasNextPage || !page.pageInfo.endCursor) break;
    cursor = page.pageInfo.endCursor;
  }
  const self = `${owner}/${repo}`.toLowerCase();
  const ours = nodes.filter((node) => node?.repository?.nameWithOwner?.toLowerCase() === self);
  const numbers = (list) => [...new Set(list.map((node) => node.number))].sort((a, b) => a - b);
  return {
    checked: numbers(ours.filter(trustedAuthor)),
    untrusted: numbers(ours.filter((node) => !trustedAuthor(node))),
  };
}
function isCriterion(entry) {
  return entry !== null && typeof entry === 'object' && !Array.isArray(entry)
    && Number.isInteger(entry.issue) && entry.issue > 0
    && typeof entry.criterion === 'string' && entry.criterion.trim().length > 0
    && CRITERIA_STATUSES.has(entry.status)
    && (entry.basis == null || CRITERIA_BASES.has(entry.basis))
    && Array.isArray(entry.evidence) && entry.evidence.every((path) => typeof path === 'string' && path.length > 0)
    && (entry.note == null || typeof entry.note === 'string');
}
// Model text lands in a table cell, so it must not end the row, split the cell,
// or open an HTML comment that hides the rest of the table. Doubling the
// backslashes before a pipe keeps a pipe the model already escaped in its cell.
function cell(text) {
  return String(text).replace(/\r?\n/g, ' ').replace(/(\\*)\|/g, '$1$1\\|').replace(/</g, '&lt;');
}
function code(path) {
  return `\`${cell(path.replace(/`/g, "'"))}\``;
}
// The collapsed block lists every path, so a cell shows only the first few.
function pathList(paths) {
  const shown = paths.slice(0, CELL_PATHS).map(code).join(', ');
  return paths.length > CELL_PATHS ? `${shown} and ${paths.length - CELL_PATHS} more` : shown;
}
function plural(count, one, many) {
  return count === 1 ? one : many;
}
function sentences(parts) {
  return parts.reduce((text, part) => (text ? `${text}${/[.!?]$/.test(text) ? ' ' : '. '}${part}` : part), '');
}
function notEvidenced(text) {
  return { status: 'Not evidenced', text };
}
// Only a path spelled the way GitHub spells it can be compared with the diff.
// Any other spelling, such as a glob, `path:line` or `a//b`, would match no
// changed file and pass.
function checkablePath(path) {
  return path === path.trim() && !/[*?{`\\]|:\d+$/.test(path) && !path.split('/').some((part) => ['', '.', '..'].includes(part));
}
function unchangedPaths(entry) {
  return [...new Set(entry.evidence.map((path) => path.replace(/^\.\/(?=.)/, '').replace(/(?<=.)\/+$/, '')))];
}
function changedPaths(entry) {
  return [...new Set(entry.evidence.map((path) => path.replace(/^\.\//, '')))];
}
function touchedFiles(named, { changedFiles, previousFiles }) {
  return [...new Set([...changedFiles, ...previousFiles])].filter((file) => named.some((path) => file === path || file.startsWith(`${path}/`)));
}
function unchangedCell(entry, { changedFiles, previousFiles, missingPaths = new Set() }) {
  const named = unchangedPaths(entry);
  if (named.length === 0) return notEvidenced('Named no file that must stay unchanged.');
  const unclear = named.filter((path) => !checkablePath(path));
  if (unclear.length > 0) return notEvidenced(`Cannot check ${pathList(unclear)}: name each file or directory by its path from the repository root.`);
  const touched = touchedFiles(named, { changedFiles, previousFiles });
  if (touched.length > 0) return notEvidenced(`This pull request changes ${pathList(touched)}.`);
  const missing = named.filter((path) => missingPaths.has(path));
  if (missing.length > 0) return notEvidenced(`This pull request's head holds no ${pathList(missing)}.`);
  if (changedFiles.length >= CHANGED_FILES_LIMIT) return notEvidenced(`GitHub lists at most ${CHANGED_FILES_LIMIT} changed files, so the check cannot tell whether these stayed unchanged.`);
  return { status: 'Evidenced', text: `This pull request leaves ${pathList(named)} unchanged.` };
}
function squash(text) {
  return text.replace(/\s+/g, ' ').trim();
}
// A quote cut out of a longer word or number reports something else: `3/3` is
// not in `13/30`, `1.3/3` or `3/3%`.
function holdsWhole(text, quote) {
  const joins = (edge) => /[\p{L}\p{N}_]/u.test(edge) ? 'word' : /[.,/:-]/.test(edge) ? 'mark' : 'none';
  const before = { word: '(?<![\\p{L}\\p{N}_-]|\\p{N}[.,/:])', mark: '(?<!\\p{N})', none: '' }[joins(quote.at(0))];
  const after = { word: '(?![\\p{L}\\p{N}_%]|[.,/:]\\p{N}|-[\\p{L}\\p{N}])', mark: '(?!\\p{N})', none: '' }[joins(quote.at(-1))];
  return new RegExp(`${before}${quote.replace(/[\\^$.*+?()[\]{}|/]/g, '\\$&')}${after}`, 'u').test(text);
}
// The body is the author's claim. The check proves the quote is there, where a
// reader sees it, and nothing about whether it is true.
// `pr-checks` finds these rows by their opening words and compares every quote
// with the current body, so the opening stays first and no quote is left out.
function bodyCell(entry, pullBody, note) {
  const quotes = [...new Set(entry.evidence.map(squash).filter(Boolean))];
  if (quotes.length === 0) return notEvidenced('Quoted no report from the pull request body.');
  const visible = squash(String(pullBody ?? '').replace(/<!--[\s\S]*?(?:-->|$)/g, ' '));
  const missing = quotes.filter((quote) => !holdsWhole(visible, quote));
  if (missing.length > 0) return notEvidenced(`The pull request body does not hold ${missing.map(code).join(', ')}.`);
  return { status: 'Evidenced', text: sentences(["Author's statement in the pull request body", note, `Quoted: ${quotes.map(code).join(', ')}`]) };
}
function evidenceCell(entry, { changed, changedFiles, previousFiles, missingPaths, pullBody }) {
  const named = changedPaths(entry);
  const inDiff = named.filter((path) => changed.has(path));
  const outside = named.filter((path) => !changed.has(path));
  const given = entry.note?.trim() ? cell(entry.note.trim()) : null;
  if (entry.status === 'not_evidenced') return notEvidenced(given || 'No evidence named.');
  // An unpaired backtick would pair with the one that opens the first path.
  const paired = given && given.split('`').length % 2 === 1;
  const note = paired ? given : given?.replace(/`/g, "'") || 'No explanation given.';
  if (entry.basis === 'pr_body') return bodyCell(entry, pullBody, note);
  if (entry.basis === 'unchanged_files') {
    const { status, text } = unchangedCell(entry, { changedFiles, previousFiles, missingPaths });
    return { status, text: status === 'Evidenced' ? sentences([note, text]) : text };
  }
  if (inDiff.length === 0) {
    const text = outside.length > 0 ? `Named ${pathList(outside)}, which this pull request does not change.` : 'Named no changed file.';
    return notEvidenced(text);
  }
  const parts = [note, pathList(inDiff)];
  if (outside.length > 0) parts.push(`${outside.length} more named ${plural(outside.length, 'path is', 'paths are')} outside this diff.`);
  return { status: 'Evidenced', text: sentences(parts) };
}
// Outside a table a code span shows a backslash or an entity as typed, so a
// path here needs neither escape.
function pathsBlock(entry, { changed, changedFiles, previousFiles }) {
  if (entry.basis === 'pr_body') return [];
  const unchanged = entry.basis === 'unchanged_files';
  const named = unchanged ? unchangedPaths(entry) : changedPaths(entry);
  const touched = new Set(unchanged ? touchedFiles(named, { changedFiles, previousFiles }) : []);
  const mark = (path) => {
    if (touched.has(path)) return ' (changed by this pull request)';
    return unchanged || changed.has(path) ? '' : ' (outside this diff)';
  };
  const items = [...new Set([...named, ...touched])].map((path) => `- \`${path.replace(/`/g, "'").replace(/\r?\n/g, ' ')}\`${mark(path)}`);
  return items.length > 0 ? ['', `**#${entry.issue}** ${cell(entry.criterion.trim())}`, '', ...items] : [];
}
// `pr-checks` reads the truncation line as missing rows, so a comment whose
// rows all fit shortens the block and ends with another line.
function withPathsBlock(lines, blocks) {
  const table = lines.join('\n');
  // ponytail: a cut can land mid-row; fine for an advisory comment this size.
  if (table.length + PATHS_CUT.length > COMMENT_LIMIT) return `${table.slice(0, 65000)}\n\nTruncated to fit GitHub's comment limit.`;
  if (blocks.length === 0) return table;
  const wrap = (list) => [table, '', '<details>', '<summary>All evidence paths</summary>', ...list, '', '</details>'].join('\n');
  const body = wrap(blocks);
  if (body.length <= COMMENT_LIMIT) return body;
  let room = COMMENT_LIMIT - wrap([]).length - PATHS_CUT.length;
  const kept = blocks.slice(0, blocks.findIndex((line) => { room -= line.length + 1; return room < 0; }));
  return `${kept.some((line) => line.startsWith('- ')) ? wrap(kept) : table}${PATHS_CUT}`;
}
function criteriaComment({ criteria, linkedIssues, untrustedIssues = [], changedFiles, previousFiles = [], missingPaths, pullBody, headSha }) {
  const lines = [CRITERIA_MARKER, '**Acceptance criteria check** · advisory, never blocks this pull request', ''];
  const untrustedNotes = untrustedIssues.map((n) => `Skipped #${n}: the check reads only issues opened by an owner, member or collaborator of this repository.`);
  if (linkedIssues.length === 0 && untrustedIssues.length === 0) {
    lines.push('Skipped: this pull request links no issue. Add `Closes #N` to the body to check its acceptance criteria.');
    return lines.join('\n');
  }
  if (linkedIssues.length === 0) return [...lines, untrustedNotes.join('\n\n')].join('\n');
  lines.push(`Checked at \`${String(headSha).slice(0, 7)}\` against ${linkedIssues.map((n) => `#${n}`).join(', ')}.`);
  const linked = new Set(linkedIssues);
  const changed = new Set(changedFiles);
  const list = Array.isArray(criteria) ? criteria : [];
  const rows = []; const blocks = []; const covered = new Set(); let malformed = 0; let unlinked = 0;
  for (const entry of list) {
    if (!isCriterion(entry)) { malformed += 1; continue; }
    if (!linked.has(entry.issue)) { unlinked += 1; continue; }
    covered.add(entry.issue);
    const { status, text } = evidenceCell(entry, { changed, changedFiles, previousFiles, missingPaths, pullBody });
    rows.push(`| #${entry.issue} | ${cell(entry.criterion.trim())} | ${status} | ${text} |`);
    blocks.push(...pathsBlock(entry, { changed, changedFiles, previousFiles }));
  }
  if (rows.length > 0) lines.push('', '| Issue | Criterion | Status | Evidence |', '|---|---|---|---|', ...rows);
  const notes = [];
  if (!Array.isArray(criteria)) notes.push('The review output carried no readable criteria list.');
  if (unlinked > 0) notes.push(`Dropped ${unlinked} ${plural(unlinked, 'entry for an issue', 'entries for issues')} this pull request does not link.`);
  if (malformed > 0) notes.push(`Dropped ${malformed} malformed ${plural(malformed, 'entry', 'entries')}.`);
  if (Array.isArray(criteria)) for (const issue of linkedIssues) if (!covered.has(issue)) notes.push(`No criteria came back for #${issue}.`);
  notes.push(...untrustedNotes);
  for (const note of notes) lines.push('', note);
  return withPathsBlock(lines, blocks);
}
async function upsertCriteriaComment({ github, owner, repo, pullNumber, body }) {
  const comments = await github.paginate(github.rest.issues.listComments, { owner, repo, issue_number: pullNumber, per_page: 100 });
  const ours = comments.find((comment) => comment?.user?.login === REVIEW_AUTHOR && typeof comment.body === 'string' && comment.body.startsWith(CRITERIA_MARKER));
  if (ours) {
    await github.rest.issues.updateComment({ owner, repo, comment_id: ours.id, body });
    return 'updated';
  }
  await github.rest.issues.createComment({ owner, repo, issue_number: pullNumber, body });
  return 'created';
}
const PATH_AT_HEAD = 'query($owner: String!, $repo: String!, $expression: String!) { repository(owner: $owner, name: $repo) { object(expression: $expression) { __typename } } }';
// A mistyped path is in no diff, so without this lookup it would pass as unchanged.
async function pathsMissingAtHead({ github, owner, repo, headSha, criteria }) {
  const entries = (Array.isArray(criteria) ? criteria : []).filter((entry) => isCriterion(entry) && entry.basis === 'unchanged_files' && entry.status === 'evidenced');
  const missing = new Set();
  for (const path of new Set(entries.flatMap(unchangedPaths).filter(checkablePath))) {
    const found = await github.graphql(PATH_AT_HEAD, { owner, repo, expression: `${headSha}:${path}` });
    if (!found?.repository?.object) missing.add(path);
  }
  return missing;
}
// Advisory: every failure warns and leaves the published review standing.
async function publishCriteria({ github, owner, repo, pullNumber, headSha, criteria, changedFiles, previousFiles }) {
  try {
    const { checked, untrusted } = await linkedIssues({ github, owner, repo, pullNumber });
    // The reviewer read the body when the run started, and an edit starts no new
    // run, so a quote counts only while the current body still holds it.
    const quotesBody = Array.isArray(criteria) && criteria.some((entry) => entry?.basis === 'pr_body');
    const pullBody = quotesBody ? (await github.rest.pulls.get({ owner, repo, pull_number: pullNumber })).data.body : '';
    const missingPaths = await pathsMissingAtHead({ github, owner, repo, headSha, criteria });
    const body = criteriaComment({ criteria, linkedIssues: checked, untrustedIssues: untrusted, changedFiles, previousFiles, missingPaths, pullBody, headSha });
    await upsertCriteriaComment({ github, owner, repo, pullNumber, body });
    return true;
  } catch (error) {
    console.warn(`Criteria check not published on pull request #${pullNumber}: ${error.message}`);
    return false;
  }
}
module.exports = {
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
};
