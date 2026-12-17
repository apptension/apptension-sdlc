'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const gatePath = path.join(__dirname, '..', 'workflows', 'external-review-gate.yml');
const relayPath = path.join(__dirname, '..', 'workflows', 'external-review-gate-relay.yml');

test('external review gate workflow keeps its trusted default-branch security shape', () => {
  const workflow = fs.readFileSync(gatePath, 'utf8');

  assert.match(workflow, /^name: External Review Gate$/m);
  assert.match(workflow, /^\s+pull_request_target:\n\s+types: \[opened, synchronize, reopened\]/m);
  assert.match(workflow, /^\s+push:\n\s+paths:\n\s+- '\.ai\/sdlc\/overlay\.yaml'/m);
  assert.match(workflow, /if: github\.event_name != 'push' \|\| github\.ref == format\('refs\/heads\/\{0\}', github\.event\.repository\.default_branch\)/);
  assert.match(workflow, /^\s+check_run:\n\s+types: \[created, rerequested, completed\]/m);
  assert.match(workflow, /^\s+status:/m);
  assert.match(workflow, /^\s+workflow_run:\n\s+workflows: \["External Review Gate Relay"\]\n\s+types: \[completed\]/m);
  assert.match(workflow, /^\s+workflow_dispatch:/m);
  assert.doesNotMatch(workflow, /^\s+pull_request:/m, 'the privileged gate workflow must only run from the default branch');
  assert.doesNotMatch(workflow, /^\s+pull_request_review:/m, 'pull_request_review runs from the PR merge commit and must stay isolated in the zero-permission relay');

  // Never check out pull request code (jobs block must not reference PR head SHA or refs/pull/).
  const jobsIdx = workflow.indexOf('\njobs:\n');
  assert.notEqual(jobsIdx, -1, 'workflow must define jobs:');
  const jobsSection = workflow.slice(jobsIdx);
  assert.doesNotMatch(workflow, /refs\/pull\//);
  assert.doesNotMatch(jobsSection, /pull_request\.head\.sha/);
  assert.match(workflow, /ref: \$\{\{ github\.event\.repository\.default_branch \}\}/);
  assert.match(workflow, /persist-credentials: false/);
  assert.match(workflow, /DEFAULT_BRANCH: \$\{\{ github\.event\.repository\.default_branch \}\}/);

  // Concurrency group keys pull_request_target on head SHA to match check_run, status, and workflow_run.
  assert.match(workflow, /group: external-review-gate-\$\{\{ github\.event\.pull_request\.head\.sha \|\| github\.event\.check_run\.head_sha \|\| github\.event\.sha \|\| github\.event\.workflow_run\.head_sha \|\| inputs\.pr_number \|\| github\.sha \}\}/);

  // Minimum permissions: statuses: write and read-only everything else.
  assert.match(workflow, /statuses: write/);
  assert.doesNotMatch(workflow, /contents: write/);
  assert.doesNotMatch(workflow, /pull-requests: write/);
  assert.doesNotMatch(workflow, /issues: write/);

  // Non-cancelling concurrency so rapid events serialize without dropping a newer verdict.
  assert.match(workflow, /cancel-in-progress: false/);
});

test('external review gate relay workflow stays zero-permission and records only an integer PR hint', () => {
  const relay = fs.readFileSync(relayPath, 'utf8');

  assert.match(relay, /^name: External Review Gate Relay$/m);
  assert.match(relay, /^\s+pull_request_review:\n\s+types: \[submitted, dismissed\]/m);
  assert.match(relay, /^permissions: \{\}$/m);
  assert.doesNotMatch(relay, /: write\b/, 'relay must hold zero write permissions');
  assert.doesNotMatch(relay, /actions\/checkout/, 'relay must not check out any code');
  assert.match(relay, /PR_NUMBER: \$\{\{ github\.event\.pull_request\.number \}\}/);
  assert.match(relay, /\^\[\s*1-9\]\[0-9\]\*\$/);
  assert.match(relay, /name: external-review-gate-relay/);
});
