'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const workflowPath = path.join(__dirname, '..', 'workflows', 'acceptance-criteria-check.yml');
const ciWorkflowPath = path.join(__dirname, '..', 'workflows', '%%CI_WORKFLOW_FILE%%');
const schemaPath = path.join(__dirname, '..', 'schemas', 'criteria-check.schema.json');

function job(source, name) {
  const match = source.match(new RegExp(`^  ${name}:\\n[\\s\\S]*?(?=^  [\\w-]+:\\n|(?![\\s\\S]))`, 'm'));
  assert.ok(match, `expected ${name} job`);
  return match[0];
}

test('standalone acceptance criteria workflow keeps its provider, permission, and trusted publisher shape', () => {
  const workflow = fs.readFileSync(workflowPath, 'utf8');

  assert.match(workflow, /^name: Acceptance Criteria Check$/m);
  assert.match(workflow, /^on:\n  workflow_call:/m);
  assert.doesNotMatch(workflow, /^\s+pull_request_target:/m);
  assert.doesNotMatch(workflow, /ref: \$\{\{ github\.sha \}\}/);
  assert.equal((workflow.match(/ref: \$\{\{ job\.workflow_sha \}\}/g) || []).length, 3);
  assert.equal((workflow.match(/repository: \$\{\{ job\.workflow_repository \}\}/g) || []).length, 3);
  assert.match(workflow, /CRITERIA_CHECK_PROVIDER: \$\{\{ vars\.CRITERIA_CHECK_PROVIDER \}\}/);
  assert.match(workflow, /openai\/codex-action@[0-9a-f]{40} {2}# v[0-9.]+\n/);
  assert.match(workflow, /sandbox: read-only/);
  assert.match(workflow, /safety-strategy: drop-sudo/);

  const validate = job(workflow, 'validate-provider');
  assert.match(validate, /HEAD_REPO: \$\{\{ github\.event\.pull_request\.head\.repo\.full_name \}\}/);
  assert.match(validate, /"\$HEAD_REPO" != "\$GITHUB_REPOSITORY"/);
  assert.match(validate, /is_fork=true/);

  const gate = job(workflow, 'criteria-gate');
  assert.match(gate, /needs\.validate-provider\.outputs\.is_fork == 'false'/);

  const claude = job(workflow, 'claude-criteria');
  assert.doesNotMatch(claude, /: write\b/);
  const inlineSchema = claude.match(/--json-schema '([^\n]+)'/);
  assert.ok(inlineSchema, 'Claude criteria job must carry inline JSON schema');
  const { $schema, ...sharedSchema } = JSON.parse(fs.readFileSync(schemaPath, 'utf8'));
  assert.deepEqual(JSON.parse(inlineSchema[1]), sharedSchema);

  const codex = job(workflow, 'codex-criteria');
  assert.doesNotMatch(codex, /: write\b/);
  assert.match(codex, /trusted-criteria\/\.github\/codex\/prompts\/criteria-check\.md/);
  assert.match(codex, /trusted-criteria\/\.github\/schemas\/criteria-check\.schema\.json/);

  const publisher = job(workflow, 'post-criteria');
  assert.match(publisher, /contents: read/);
  assert.match(publisher, /issues: write/);
  assert.match(publisher, /pull-requests: read/);
  assert.doesNotMatch(publisher, /contents: write/);
  assert.doesNotMatch(publisher, /pull-requests: write/);
  assert.doesNotMatch(publisher, /ANTHROPIC_API_KEY|OPENAI_API_KEY/);
  assert.match(publisher, /artifact-ids:/);
  assert.match(publisher, /typeof parsed\.head_sha !== 'string'/);
  assert.match(publisher, /\['checked', 'skipped'\]\.includes\(parsed\.outcome\)/);
  assert.match(publisher, /publishCriteria/);
  assert.match(publisher, /previousFiles: files\.filter\(\(file\) => file\.status === 'renamed'\)/, 'a renamed file must count as changed under its old name');
});

test('CI workflow calls standalone criteria-check workflow when wired', () => {
  if (!fs.existsSync(ciWorkflowPath)) return;
  const ci = fs.readFileSync(ciWorkflowPath, 'utf8');
  if (!/^  criteria-check:/m.test(ci)) return;
  const criteriaJob = job(ci, 'criteria-check');
  assert.match(criteriaJob, /uses: .*acceptance-criteria-check\.yml/);
  assert.match(criteriaJob, /issues: write/);
  assert.doesNotMatch(criteriaJob, /contents: write/);
  assert.doesNotMatch(criteriaJob, /pull-requests: write/);
});
