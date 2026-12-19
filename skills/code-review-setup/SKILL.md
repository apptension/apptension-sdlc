---
name: code-review-setup
description: Use when installing automated code review in a repo — copying the bundled review workflow, scripts, prompt, and schema, substituting only the per-repo keys. Trigger on intent like "set up automated code review", "install the review workflow", "set up automated PR review for this repo", or when the setup skill offers it for the automated-review-workflow gap. Safe to re-run; a repo whose files already match is a no-op.
requires:
  - id: automated-review-workflow
    label: Automated code review on pull requests
    area: ci
    confirm: true
    guest_filable: false
    detect:
      matches: 'claude-code-action|openai/codex-action|coderabbit|reviewdog|pr-agent|external-review-gate'
      in: .github/workflows
    intent: >-
      Every pull request gets an automated first-pass code review before
      a human looks at it, surfacing likely issues early so reviewer
      time goes to judgment calls a machine cannot make.
    grants:
      - Read access to pull requests for an analysis job that calls the
        hosting API, plus write access isolated to the trusted publisher
        job — the analysis has to read the PR and the publisher has to
        post its findings, but the model-provider credential must never
        share a job with write authority.
      - An allowed-tools scope limited to exactly the commands the
        review step issues (e.g. viewing a PR, diffing a PR, checking
        auth, making an authenticated API call) — never a blanket shell
        allowance, since an unscoped shell tool can do far more than
        review.
      - The model-provider credential the review step calls (e.g. an
        API key), scoped to this workflow only.
---

# Installing automated code review

This skill copies a working review setup into a repo, so the next engineer
does not rebuild it from prose. It supports two modes:

- **Bundled review:** installs the provider-selected review workflow, trusted
  publisher, and advisory acceptance-criteria check, reporting the
  `Automated Code Review` required check from the CI workflow.
- **External review gate:** for repos reviewed by external GitHub apps declared
  under `review.reviewers` in `.ai/sdlc/overlay.yaml`. Installs the trusted
  default-branch gate that reports `Automated Code Review` as a commit status
  from those reviewers' signals without installing the bundled review, and
  optionally installs a standalone acceptance-criteria check workflow beside it.

The bundle in `templates/` is the general shape, and seven `%%…%%` tokens carry
everything that differs per repo.

`pr-checks` is the other half: it watches the reviews this workflow
posts. It does not install anything, and this skill does not monitor
anything.

## What this installs

| Template | Target in the repo |
|---|---|
| `automated-code-review.yml` | `.github/workflows/automated-code-review.yml` |
| `automated-review.js` | `.github/scripts/automated-review.%%EXT%%` |
| `automated-review.test.js` | `.github/scripts/automated-review.test.%%EXT%%` |
| `automated-code-review.workflow.test.js` | `.github/scripts/automated-code-review.workflow.test.%%EXT%%` |
| `ai-telemetry.js` | `.github/scripts/ai-telemetry.%%EXT%%` |
| `ai-telemetry.test.js` | `.github/scripts/ai-telemetry.test.%%EXT%%` |
| `fetch-ci-results.js` | `.github/scripts/%%FETCH_SCRIPT%%.%%EXT%%` |
| `fetch-ci-results.test.js` | `.github/scripts/%%FETCH_SCRIPT%%.test.%%EXT%%` |
| `review-prompt.md` | `.github/codex/prompts/review.md` |
| `review-rules.md` | `.github/review/rules.md` |
| `review-findings.schema.json` | `.github/schemas/review-findings.schema.json` |
| `scripts-package.json` | `.github/scripts/package.json`, `js` flavor only |
| `ci-review-jobs.yml` | Appended to `jobs:` in `.github/workflows/%%CI_WORKFLOW_FILE%%` (bundled review mode) |
| `ci-concurrency.yml` | Inserted after `on:` in `.github/workflows/%%CI_WORKFLOW_FILE%%`, its own gate row |
| `external-review-gate.yml` | `.github/workflows/external-review-gate.yml` (external review gate mode) |
| `external-review-gate-relay.yml` | `.github/workflows/external-review-gate-relay.yml` (external review gate mode) |
| `external-review-gate.js` | `.github/scripts/external-review-gate.%%EXT%%` (external review gate mode) |
| `external-review-gate.test.js` | `.github/scripts/external-review-gate.test.%%EXT%%` (external review gate mode) |
| `external-review-gate.workflow.test.js` | `.github/scripts/external-review-gate.workflow.test.%%EXT%%` (external review gate mode) |
| `acceptance-criteria-check.yml` | `.github/workflows/acceptance-criteria-check.yml` (optional standalone criteria check) |
| `acceptance-criteria-check.workflow.test.js` | `.github/scripts/acceptance-criteria-check.workflow.test.%%EXT%%` (optional standalone criteria check) |
| `criteria-prompt.md` | `.github/codex/prompts/criteria-check.md` (optional standalone criteria check) |
| `criteria-check.schema.json` | `.github/schemas/criteria-check.schema.json` (optional standalone criteria check) |
| `ci-criteria-jobs.yml` | Appended to `jobs:` in `.github/workflows/%%CI_WORKFLOW_FILE%%` (optional standalone criteria check) |

`ci-review-jobs.yml`, `ci-criteria-jobs.yml`, and `ci-concurrency.yml` are
fragments. They edit the repo's CI file and write no file of their own.
Installing the standalone acceptance-criteria check also copies
`automated-review.%%EXT%%` (which holds `publishCriteria`),
`automated-review.test.%%EXT%%`, `ai-telemetry.%%EXT%%`,
`ai-telemetry.test.%%EXT%%`, and `scripts-package.json` (`js` flavor only).

In **external review gate** mode, `external-review-gate.yml` runs on default-branch
events (`pull_request_target`, `check_run`, `status`, `workflow_run` from the
zero-permission `external-review-gate-relay.yml`, and `workflow_dispatch`),
reads `.ai/sdlc/overlay.yaml` from the default branch only, and publishes the
`Automated Code Review` commit status onto each open pull request's live head
commit. Any one reviewer listed in `review.reviewers` passes the gate when it
submits a review on the head commit (`APPROVED`, `COMMENTED`, or
`CHANGES_REQUESTED`) or its configured `check` concludes strictly `success`
(never `skipped` or `neutral`). When no named reviewer passes, a non-bot
maintainer's `APPROVED` review on the exact head commit with write access or
higher (`admin`, `maintain`, or `write` via the collaborator permission API)
passes the gate for human merge only (`pr-checks` does not arm auto-merge on
it). The gate reports `failure` only when every named reviewer declares a
`check` and all of those checks finished without passing; otherwise it stays
`pending`. On `check_run` and `status` events, the gate exits early without
listing pull requests when the check or status name is not a configured
reviewer check.

The review workflow runs only on `workflow_call`. The CI file's
`review` job, named `Review`, calls it on a `pull_request` event once
the CI jobs in `%%CI_NEEDS%%` finish, on any outcome, so no job holds a
runner while CI runs. It passes the two model keys by name. Its
`review-result` job reports `Automated Code Review`, the check branch
protection requires, and passes only when the review succeeded. The
required name lives in the CI file because a called workflow's jobs
show as `Review / <job>`. Off a pull request, `review-result` is skipped
under the name `Automated Code Review (not a pull request)`, because a
skipped job reports success and must never satisfy the required check.

The review workflow selects one provider per repo, Claude or Codex, and
fails closed on any other value. Claude and Codex both start after the
CI jobs in `%%CI_NEEDS%%` finish. Codex also reads those jobs' results
from its own run: `%%FETCH_SCRIPT%%` lists the run's jobs, each from
the newest attempt that ran it, leaves out the review's own, and writes
the CI conclusion, the failed jobs and the end of each failed job's log
to `.review-context/%%CI_RESULTS_FILE%%`. A CI job outside `%%CI_NEEDS%%`
that is still running shows there as unfinished. Both providers emit
the same structured findings, and one trusted publisher validates and
posts them. The tests ship with the machinery and assert its
load-bearing shape: the Codex action's SHA pin, the permission split,
the round cap.

Each provider job ends by running `ai-telemetry` from the workflow's own
commit, never from the pull request. It records the run's tokens, turns,
duration and, for Claude, cost, uploads them as the `ai-telemetry`
artifact, and adds one line to the job summary. It never fails the job:
a run it cannot read is recorded as unavailable, with the reason.

`scripts-package.json` pins `.github/scripts/` to CommonJS so the `js`
flavor keeps running if the repo's root package.json ever declares
`"type": "module"`. It installs only with the `js` flavor: the `cjs`
extension already enforces CommonJS, and in an ESM-rooted repo the pin
would silently rescope any existing `.js` scripts in that directory.

## The per-repo keys

Resolve every token before writing anything. Detection proposes;
the human confirms. A value you cannot detect is a question, never a
guess.

| Token | How it resolves |
|---|---|
| `%%CI_WORKFLOW_FILE%%` | The workflow file that runs the repo's verification suite on pull requests. It takes both fragments and calls the review. `verify.yml` here means nothing elsewhere, so read `.github/workflows/` for files with `pull_request` triggers and ask which one is the suite. |
| `%%CI_NEEDS%%` | The CI jobs the review or standalone criteria check starts after, as a YAML flow list such as `[verify]`. Propose every job no other job needs, reading the CI file with any installed `review`, `review-result`, and `criteria-check` jobs taken out: `review-result` needs `review`, so proposing an installed job makes a cycle GitHub rejects. On a re-run, propose the installed `review` or `criteria-check` job's own `needs:`. The human confirms. |
| `%%REVIEW_USES%%` | The `uses:` target of the bundled review call. Derived, not asked: [Two install steps](#two-install-steps) gives the rule. |
| `%%CRITERIA_USES%%` | The `uses:` target of the standalone acceptance-criteria call (`./.github/workflows/acceptance-criteria-check.yml` before merge to `<branch>`, then `<owner>/<repo>/.github/workflows/acceptance-criteria-check.yml@<branch>`). Derived by the same two-step rule as `%%REVIEW_USES%%`. |
| `%%CI_RESULTS_FILE%%` | Filename under `.review-context/` that the fetch script writes the CI run's results to. Default `ci-results.md`; keep an existing install's name on re-run. |
| `%%FETCH_SCRIPT%%` | Basename of the script that reads the CI run's results. Default `fetch-ci-results`; keep an existing install's name on re-run. |
| `%%EXT%%` | `cjs` when the repo's root package.json declares `"type": "module"`, else `js`. Derived, not asked. |

Two more answers come from the human, not from tokens:

- **The install mode and provider:** bundled review (`claude` or `codex`,
  asked and never defaulted because it selects the paid API key), or
  external review gate (no model key needed for the gate itself). When
  installing the external review gate, ask whether to also install the
  standalone acceptance-criteria check workflow (which asks for `claude` or
  `codex` via `CRITERIA_CHECK_PROVIDER`). If the human declines the standalone
  criteria check and `.ai/sdlc/overlay.yaml` does not set
  `auto_merge.criteria_check: off`, state clearly that auto-merge arming stays
  off (arming precondition 4 requires `<!-- criteria-check -->`) until they
  either install the standalone criteria-check workflow or opt out with
  `auto_merge.criteria_check: off` in `.ai/sdlc/overlay.yaml`.
- **CI wiring** (optional): a CI step running
  `node --test .github/scripts/*.test.<ext>`, where `<ext>` is the
  resolved `%%EXT%%` value, so the installed tests keep asserting the
  workflow's shape. Node's test runner takes files and globs, not a
  directory: given `.github/scripts` alone it fails with
  `MODULE_NOT_FOUND` and runs no test. Offered as its own approval row because it
  edits an existing workflow file; declining leaves the tests runnable
  locally.

## Two install steps

GitHub runs a call only when the called workflow's `on:` includes
`workflow_call`. A CI file pinned to a branch whose copy lacks that
trigger fails its whole run, CI jobs included. So an install lands in
two pull requests, and `%%REVIEW_USES%%` records which one this run
writes.

Read the integration branch's copy of the review workflow:

```
gh api "repos/<owner>/<repo>/contents/.github/workflows/automated-code-review.yml?ref=<branch>" -H 'Accept: application/vnd.github.raw'
```

`<owner>/<repo>` is the repo being installed, from
`gh repo view --json nameWithOwner`. The review refuses trusted files
from any other repository. `<branch>` is the integration branch from
the `Branching model` binding: a row naming a branch gives that branch,
an absent row gives `Default branch`, and `unknown` is a question for
the human.

| The branch's copy | `%%REVIEW_USES%%` | Step |
|---|---|---|
| Absent (404), or its `on:` has no `workflow_call` | `./.github/workflows/automated-code-review.yml` | 1. The CI file calls the review from its own commit. The install pull request's CI run reviews it with the files it adds. |
| Its `on:` has `workflow_call` | `<owner>/<repo>/.github/workflows/automated-code-review.yml@<branch>` | 2. The CI file calls the integration branch's copy. |

Step 1 leaves a gap. Under the `./` call, the review workflow and every
file it checks out at `job.workflow_sha` come from the pull request's
own commit, so a pull request can change the prompt, schema and scripts
its own review runs with. The gap stays open until the pin merges.

Whenever this run renders `./`, the gate carries a follow-up issue for
the repo's tracker, titled
`Pin the automated code review call to <branch>`. It asks to pin the
review call to
`<owner>/<repo>/.github/workflows/automated-code-review.yml@<branch>`
once the install merges, by re-running `code-review-setup`. Its body
says why: until then a pull request can change its own review prompt.
Nothing else runs after the merge, so this issue is what brings step 2
back.

One open follow-up issue serves every run until the pin merges. Search
the tracker's open issues by that title first; under GitHub Issues:

```
gh issue list --state open --search 'in:title "Pin the automated code review call"'
```

An open match is the follow-up issue: the gate shows it, the write step
files nothing, and the report names it. With none open, the gate
carries a new draft, written through the `issue-authoring` skill.

A re-run that finds the CI file calling `./` while the branch's copy
has `workflow_call` renders the pin. With every other file current, the
`uses:` line is the one change it offers.

The standalone acceptance-criteria check workflow uses the same two-step rule
for `%%CRITERIA_USES%%` and `.github/workflows/acceptance-criteria-check.yml`,
with follow-up issue title `Pin the acceptance criteria check call to <branch>`.
The external review gate workflows (`external-review-gate.yml` and
`external-review-gate-relay.yml`) use default-branch triggers directly and need
no second pin step; their triggers activate once merged to the default branch.

## One schema across repos

Variables and secrets have the same names in every repo this skill
touches, so an operator who knows one install knows them all.

| Kind | Name | Value |
|---|---|---|
| Actions variable, required (bundled review) | `AUTOMATED_REVIEWER` | `claude` or `codex` |
| Actions variable, required (standalone criteria check) | `CRITERIA_CHECK_PROVIDER` | `claude` or `codex` |
| Actions variable, optional | `AUTOMATED_REVIEW_ROUNDS` | Completed-review cap per PR; unset means 3. The workflow fails closed on a non-integer. Raising it is a cost decision the operator makes knowingly. |
| Actions variable, optional | `CODEX_REVIEW_TIMEOUT_MINUTES` | Codex provider-step timeout; unset means 12. Must be a positive integer no greater than 352. The workflow derives a job timeout eight minutes higher so setup and publishing retain their margin. |
| Actions variables, optional | `CLAUDE_REVIEW_MODEL`, `CLAUDE_REVIEW_EFFORT`, `CODEX_REVIEW_MODEL`, `CODEX_REVIEW_EFFORT` | Model and effort overrides; unset uses the workflow's defaults: `gpt-6-luna` for Codex |
| Secret | `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` | Exactly the one matching the selector |
| Bindings row | `Automated reviewer` | The selector value, recorded in the repo's Dev flow bindings table |
| Bindings row | `Automated review blocks merge` | `yes` or `no`, read from the integration branch's rules, or `unknown`. `implement-issue` fixes small deferred minors before the PR opens only when it reads `yes` |

## The install procedure

1. **Pre-flight.** `gh auth status` succeeds; the operator can set
   repository variables (needs admin); the repo's bindings are found,
   `T` being `tools/sdlc-tools` beside this `SKILL.md`:

   ```bash
   uv run --project "$T" sdlc-tools bindings
   ```

   Exit 2 means a bindings row holds a value outside its list: **stop**
   and show its `error:` and `hint:` lines, so the human fixes the row.

   It prints `found: true`, its `path`, from the repository's top level,
   is the instruction file step 4's row diffs edit, and its `Branching
   model` row names the integration branch. With `T` absent, say
   `apptension-sdlc` has to be reinstalled and ask the human for each value
   the bindings would settle: the integration branch, the instruction file
   that holds the Dev flow bindings, and its current `Automated reviewer`
   and `Automated review blocks merge` values, which stand in for the
   bindings everywhere below. The install proceeds, and step 8 skips the
   record. Read whether an open review thread blocks a merge
   into that branch, from both places GitHub can require it:

   ```bash
   gh api repos/<owner>/<repo>/branches/<branch>/protection \
     --jq '.required_conversation_resolution.enabled'
   gh api repos/<owner>/<repo>/rules/branches/<branch> \
     --jq '[.[] | select(.type == "pull_request")
            | .parameters.required_review_thread_resolution] | any'
   ```

   `<branch>` goes into both paths URL-encoded, so `release/1.x` is
   `release%2F1.x`. The branch-rules endpoint returns only rules a ruleset
   actively enforces. Either read printing `true` gives `yes`. Both reads
   succeeding with no `true` gives `no`; a protection read that answers 404
   `Branch not protected` counts as `false`. Any other failure gives
   `unknown`, and the gate asks. Inventory `.github/workflows/` for existing
   automated review workflows, including a differently named prior
   install. A missing prerequisite is named to the human, not worked
   around.
2. **Resolve** the install mode, tokens, and provider (if any), then render
   every selected template in memory, contents and target paths both.
   - **Bundled review mode:** render the CI file whole with `ci-review-jobs.yml`
     at the end of `jobs:` (or in place of a prior install's `review` and
     `review-result`) and `ci-concurrency.yml` after `on:` unless the file
     already has a workflow-level `concurrency:`.
   - **External review gate mode:** render the five gate files (plus
     `scripts-package.json` for `js` flavor), and check `.ai/sdlc/overlay.yaml`
     for non-empty `review.reviewers` (warning if absent or empty, since the
     gate fails closed without reviewers). When the operator also installs the
     standalone acceptance-criteria check, render its workflow, prompt, schema,
     shared scripts, and splice `ci-criteria-jobs.yml` at the end of `jobs:` in
     `%%CI_WORKFLOW_FILE%%` (or in place of a prior `criteria-check` job) plus
     optional `ci-concurrency.yml`.
3. **Compare against the repo.** Files alone do not decide the no-op.
   Check the configuration beside them:
   - **Bundled review:** `gh variable list` shows `AUTOMATED_REVIEWER` at the
     resolved value (and any approved optional variables at theirs),
     `gh secret list` shows the matching key's name, and the bindings
     `sdlc-tools bindings` prints carry `Automated reviewer` and `Automated
     review blocks merge` matching step 1's read.
   - **External review gate:** `.ai/sdlc/overlay.yaml` declares non-empty
     `review.reviewers`, and the bindings `sdlc-tools bindings` prints
     carry `Automated review blocks merge` matching step 1's read. When the
     standalone acceptance-criteria check is also selected, `gh variable list`
     shows `CRITERIA_CHECK_PROVIDER` at the resolved value and `gh secret list`
     shows the matching key's name.

   An `unknown` `Automated review blocks merge` row is a gate question, never a
   match. Every rendered file byte-equal to its target, the CI file carrying
   any selected fragment, AND the configuration current, with no competing
   review workflow: run step 8 on the template files, which records an
   unrecorded or older install, then report "already installed, nothing to
   write" and stop. That is the no-op re-run. The two optional rows,
   concurrency and CI wiring, do not decide it. Matching files with missing or
   different configuration, an interrupted install or a re-run that changes the
   provider, proceed to the gate carrying only the configuration deltas. A
   target file that exists and differs: show the diff. A competing workflow:
   show its path and ask whether to remove it or stop. Installing beside it is
   not an option, because it would duplicate reviews and provider cost.
   Replacing a repo's review machinery is the human's call on a per-file basis,
   never silent.
4. **The gate.** Present one approval covering:
   - the full file list with rendered contents (or diffs);
   - the CI file's diff when bundled review, standalone criteria check,
     concurrency, or CI wiring edits it;
   - the variables to set (`AUTOMATED_REVIEWER` for bundled review,
     `CRITERIA_CHECK_PROVIDER` for standalone criteria check; none for the
     external review gate alone);
   - the bindings-row diffs in the located instruction file (`Automated
     reviewer` in bundled mode, and `Automated review blocks merge` in every
     mode; an `unknown` read, or an existing row that differs from it, is asked
     here as a yes or no);
   - every competing workflow approved for removal;
   - the follow-up issue, when `%%REVIEW_USES%%` or `%%CRITERIA_USES%%` renders
     `./`: the open one, or a new draft;
   - in external review gate mode when the standalone acceptance-criteria check
     is declined and `auto_merge.criteria_check` is not `off`, an explicit note
     that auto-merge arming stays off until either the standalone criteria
     check is installed or `auto_merge.criteria_check: off` is set in
     `.ai/sdlc/overlay.yaml`;
   - the optional concurrency row (when editing a CI file). `ci-concurrency.yml`
     keys a workflow-level group on the pull request, so a new push cancels
     that pull request's older run, CI and review together, and a rerun waits
     instead of cancelling. Recommended. A CI file that already has a
     workflow-level `concurrency:` keeps it: the gate shows that block and
     drops the row;
   - the optional CI-wiring row.

   Nothing is written, removed or filed until the human approves.
   Either optional row can be declined without declining the rest.

   When installing a CI-called workflow (bundled review or standalone criteria
   check), the gate stops on three findings in the CI file and names each:
   - A `paths` or `branches` filter on its `pull_request` trigger. A
     pull request the filter skips gets no CI run, so it gets no review or
     criteria check and the required check never reports. The human removes the
     filter, or approves knowing a filtered pull request never gets the
     check.
   - A file that runs only on `pull_request_target`. The called workflow runs
     inside a `pull_request` CI run, so this skill does not install
     there, and the install stops.
   - A job with the id `review` or `review-result` (bundled mode) or
     `criteria-check` (standalone criteria mode) that a prior install did not
     write. When a prior install wrote those jobs, step 2 replaces them. Any
     other job under those ids collides with the fragment's fixed job ids, so
     the install stops until the human renames it.
5. **Write** the approved template files, apply any approved fragments to the
   CI file, and update the located instruction file's `Automated review blocks
   merge` row to the approved value (plus `Automated reviewer` in bundled
   review mode), adding any updated row where it is absent. Remove each
   competing workflow the human approved. When the gate carried a new
   follow-up issue draft, file it through `issue-authoring`; the gate's
   approval is its yes. Leave every file change uncommitted. No commit, no push, no
   pull request: the operator reviews and lands the change through the
   repo's own flow.
6. **Set variables** the human approved via
   `gh variable set AUTOMATED_REVIEWER --body <value>` (bundled review) or
   `gh variable set CRITERIA_CHECK_PROVIDER --body <value>` (standalone
   criteria check), and any optional ones the same way. When a model-backed
   workflow was installed, print the exact secret command,
   `gh secret set ANTHROPIC_API_KEY` or `gh secret set OPENAI_API_KEY` to match
   the selector, for the operator to run themselves. Skip this step when
   installing the external review gate alone. The key's value never passes
   through this session.
7. **Check for residue.** `grep -rn '%%' <written files>`, the CI file
   included, finds a token that survived substitution. Any hit is a
   failed install to fix before reporting done.
8. **Record the install.** `T` is `tools/sdlc-tools` beside this
   `SKILL.md`. When that directory is absent, skip this step, report the
   install as unrecorded, and say `apptension-sdlc` has to be reinstalled. Pass
   every template file step 5 wrote, from the target map (all installed
   workflows, scripts, prompts, and schemas). Leave out the repo's CI workflow,
   `.github/workflows/%%CI_WORKFLOW_FILE%%`, which the repo owns and step 5
   only splices fragments into:

   ```bash
   uv run --project "$T" sdlc-tools install-record <written template files>
   ```

   It writes each file's plugin version and SHA-256 to
   `.ai/sdlc/installed.json`, so `sdlc-tools inspect` can later tell a
   current install from an outdated or edited one. Leave the file
   uncommitted with the rest.
9. **Report** what was written, which variables were set, the secret
   command still to run (when a model-backed workflow was installed), the
   follow-up issue, filed or already open, when there is one, and that branch
   protection requires `Automated Code Review`. For the bundled review, the CI
   file's `review-result` job reports it and the review workflow's own jobs
   show as `Review / <job>`. For the external review gate, the gate writes a
   commit status with context `Automated Code Review` and reads
   `.ai/sdlc/overlay.yaml` from the default branch only:
   - Tell the operator to pin the required check's **expected source** to
     **GitHub Actions** in the branch protection rule or ruleset. Without that
     pin, any account or installed app with `statuses: write` can post a
     commit status with context `Automated Code Review`.
   - Note that the external review gate reads `.ai/sdlc/overlay.yaml` from the
     default branch only; if the repo's pull requests target another
     long-lived branch (such as `develop`) with a different overlay, keep
     `review.reviewers` current on the default branch.
   - If the standalone acceptance-criteria check was declined and
     `auto_merge.criteria_check` is not `off` in `.ai/sdlc/overlay.yaml`,
     restate that auto-merge arming stays off until either the standalone
     criteria job is installed or `auto_merge.criteria_check: off` is set.

## The one code adaptation point

`%%FETCH_SCRIPT%%` renders CI results generically: failed job names
plus the end of each failed job's log. That is the honest common
denominator, and most repos should keep it. A repo whose suite buries
failures in noisy logs can rewrite the renderer half of the script,
the functions that turn the run's jobs and logs into markdown, to parse
its own runner's output into named failures. For pytest, that means
extracting `FAILED test_name - message` lines into per-test sections.
The half that reads the run never changes; adapt only what renders.

## The security shape is copied, not edited

The workflow's value is that its security decisions are already made.
Every install keeps, unchanged:

- The CI file calls the review pinned to the integration branch,
  `<owner>/<repo>/.github/workflows/automated-code-review.yml@<branch>`,
  so every pull request runs that branch's copy. The pin resolves when
  the run starts, so a pull request opened before a review file merged
  still runs it. A pull request changes its own review only by editing
  a workflow file: the `uses:` line in its CI file, which its diff
  shows.
- The review checks out its trusted files, the Codex prompt, the
  shared review rules, the schema, the fetch script and the publisher,
  from `job.workflow_repository` at `job.workflow_sha`, never
  `github.sha`, which under `pull_request` is the pull request's merge
  commit. Claude's prompt and schema sit in the workflow file itself,
  and its job reads the shared rules through the contents API at
  `job.workflow_sha`. A step before each trusted read fails the job
  when `job.workflow_sha` is
  not a 40-character commit SHA or `job.workflow_repository` is not
  this repository, because an empty ref would check out the caller's
  commit, which is pull request code. PR-controlled code never runs in
  a job holding a secret or write scope. Under step 1's `./` call
  neither this bullet nor the one above holds until the pin merges;
  [Two install steps](#two-install-steps) says why, and how the
  follow-up issue closes the gap.
- The credential split: analysis jobs hold the model key and read-only
  permissions; the publisher holds `contents: write`,
  `pull-requests: write`, `issues: read` and no model key. Contents is
  there because GitHub gates the `resolveReviewThread` mutation behind
  it, not because any step writes to the repository. Issue read access
  lets the publisher look up the issues a pull request closes, so the
  criteria comment's skip line and issue list never come from model
  output. The trusted checkout is what keeps that safe: the publisher
  runs the review workflow's own commit only. The CI file's `review` job
  grants the union of these permissions, and each called job narrows
  them to its own. Codex receives the key through the action's proxy
  rather than its environment, and explicit `drop-sudo` prevents the
  agent from inspecting the privileged proxy process.
- Fork pull requests fail the check. `validate-provider` fails when the
  pull request's head repository is not this repository, a deleted fork
  included, because a fork's CI run gets no secrets. `Automated Code
  Review` goes red; a maintainer reviews by hand and merges past the
  rule, or pushes the branch into this repository.
- The publisher downloads the provider's review artifact by its ID. The
  pull request's own CI jobs share the run and could upload an artifact
  under the same name. A step before the download fails on an empty or
  non-numeric ID, because a download with no name and no ID takes every
  artifact in the run.
- The review workflow has no concurrency group at any level. Only the
  CI file's supersede group cancels a review, and only from a run's
  first attempt, so a rerun never cancels. GitHub creates a pull
  request's runs in push order as a rule but does not guarantee it, so
  a late run for an older head can still cancel the current head's run.
  `pr-checks` reruns that cancelled run. Each review starts when its
  own CI finishes, so reviews for two pushes can start in either order,
  and a group inside the review workflow would let an older head's
  round cancel the newest one's. `review-round` reads the live pull
  request head first. When a newer push moved it, the round calls no
  provider and `Review verdict` fails with a notice that the newer
  head's run reviews it. That red check lands on the old commit, not on
  the pull request's head. The publisher repeats the head check before
  posting, so a repo that declines the supersede group pays at most one
  model call per superseded head.
- Findings land on any line of the diff, context lines included, which
  matches what GitHub accepts on a hunk. A finding outside the diff is
  dropped from the inline comments, so a provider cannot comment on a
  line the pull request does not touch. The review body keeps it under
  `Findings outside the diff:`, as `` **`path:line`** `` and its text,
  and the whole body is cut at 60,000 characters with a `[truncated]`
  ending, below GitHub's 65,536-character limit. On a long round a
  finding's text can stop partway and later findings drop out. The publisher also
  rejects stale-head, duplicate, malformed, and failed output.
- Codex reviews the pull request head, not the merge commit, and reads
  `git diff origin/<base.ref>...HEAD`: the three-dot diff GitHub shows on
  the pull request. The files on disk, that diff and the publisher's line
  map then number lines the same way, and commits merged to the base
  since the branch point stay out of the review. The prompt asks for a
  line the diff shows, added or context, and sends a defect on a deleted
  line to the nearest new-side line in the same hunk.
- Both providers read the rules they share from one file,
  `.github/review/rules.md`: the Codex prompt holds the line
  `<!-- review-rules -->` where the rules go, and the Claude prompt takes
  them from the rules step's output. A rule edited there reaches both
  providers.
- A later round re-files a finding only when its earlier thread is
  resolved or outdated. While the thread is open, the round names it in
  the summary and leaves it open. The fetch step writes each thread's
  state to `.review-context/prior-review-threads.jsonl`; a failed read
  leaves the file empty, and the reviewer counts every thread as open.
- Each round reviews the full pull request diff against its base and reports
  every actionable finding it identifies in that round. A finding in code
  unchanged since an earlier round still belongs in the current report;
  the reviewer treats the delay as its own miss.
- The Codex provider action pinned to a commit SHA. The Claude action
  and GitHub's first-party actions track major version tags. That is a
  deliberate trust call, and tightening it is the repo owner's
  decision.
- The round cap and same-head suppression run before the provider; the
  publisher repeats both checks before writing, so no configuration
  path skips them or spends model budget twice on one head.
- `review-round` stops a pull request with merge conflicts before the
  round count. GitHub starts no CI run on a conflicted pull request, so
  this catches a conflict that lands while the CI run is under way. It
  reads `mergeable` every 10 seconds for up to 2 minutes, fails with an
  error naming the base branch when GitHub reports a conflict, and lets
  the review run when the value stays unknown. The failure skips every
  provider job and posts no review, so it costs no round. The step's
  comment in the workflow says why.
- Draft pull requests are reviewed; a same-head repeat is suppressed.
- The Codex step carries its configurable timeout below the job's and
  `continue-on-error: true`, so a provider that writes a complete
  review and then hangs still gets that review published. The job keeps
  eight minutes beyond the step timeout for setup and publishing.
- A review contains at most 50 inline findings, the maximum GitHub
  accepts in one review request; larger provider output fails validation.
- Thread resolution stays with the publisher. A round names the threads
  it confirms addressed by the id of the comment rooting each one, so
  its output carries no handle that resolves anything by itself, and the
  publisher resolves one only after checking that the comment belongs to
  a review this workflow itself submitted on this pull request, that the
  thread is still unresolved, and that this round re-filed no finding
  at its location. The bot login alone is not enough, since every
  workflow using the hosting token shares it. A rejected id or a failed
  API call warns and leaves the published review successful.
- The acceptance criteria check is advisory. Each provider reads the
  issues the pull request closes in this repository and reports each
  acceptance criterion as evidenced or not, naming changed paths, paths
  that stay unchanged, or quotes from the pull request body. An
  issue body enters the same model call that writes the findings and
  names the threads to resolve, so whoever edits it can steer the round.
  The fetch and the publisher therefore read only issues an owner,
  member or collaborator opened, plus those `claude[bot]` filed, and the
  comment names every issue it skipped. The Claude provider's Bash
  tools are `gh pr` and `git` reads, so an issue body reaches the model
  only through that filter. In a
  round that published a review, the publisher keeps one comment marked
  `<!-- criteria-check -->` up to date, and renders a criterion as
  evidenced only when the publisher confirms the evidence: a named path
  is in the diff, every path that must stay unchanged exists and is out of it, or
  every quote is in the body. A body quote is the author's statement, and
  the row says so. An evidenced row gives the provider's explanation, then
  at most three paths, and a collapsed block lists every path. A pull request that closes no issue gets a one-line skip. A failed
  issue read in the provider job, or a failed read or write in the
  publisher, warns and leaves the published review successful. The
  criteria ride in the review's own provider call, so a provider call
  that fails still fails the review.

- In external review gate mode, the privileged workflow
  (`external-review-gate.yml`) triggers on default-branch events
  (`pull_request_target`, default-branch `push` on `.ai/sdlc/overlay.yaml`,
  `check_run` on `created`, `rerequested`, and `completed`, `status`,
  `workflow_run`, `workflow_dispatch`), checks out only the default branch
  (never pull request code), reads `.ai/sdlc/overlay.yaml` from the default
  branch only (preventing a pull request or an unmerged branch from editing its
  own reviewer list), verifies each configured check run's GitHub App slug or
  commit status creator login against the configured reviewer (so a pull
  request cannot forge a passing check by adding a matching Actions job), holds
  `statuses: write` and read-only scopes only, and re-queries live GitHub APIs
  before posting `Automated Code Review` onto each open pull request's live
  head SHA. Because `pull_request_target` loads the workflow definition from
  the pull request's base branch, any non-default target branch carrying
  `external-review-gate.yml` must also be protected against untrusted pushes
  (or `pull_request_target.branches` restricted to protected base branches).
  `pull_request_review` runs in a separate zero-permission relay
  (`external-review-gate-relay.yml`, `permissions: {}`) that writes only an
  integer pull request number hint and wakes the trusted gate via
  `workflow_run`, so fork pull requests stay safe and still update the status.
  The human maintainer fallback verifies `write`, `maintain`, or `admin` via
  the collaborator permission API (never `author_association`), failing closed
  on errors and excluding bots and the pull request author.
- In standalone acceptance-criteria check mode, `acceptance-criteria-check.yml`
  keeps the same `workflow_call` pin, `job.workflow_sha` and
  `job.workflow_repository` checks, fork skip (running no provider or publisher
  job on forks while leaving fork CI green), read-only provider job,
  artifact-ID download, and separate trusted `post-criteria` publisher
  (`contents: read`, `issues: write`, and `pull-requests: read` only, no
  `contents: write` or model keys) as the bundled review.

An edit to any of these is a security decision for the repo's owner,
not a substitution this skill performs.

## After the install

The operator commits the files through the normal flow. The install
pull request's own CI run exercises the workflow. Under step 1's `./`
call it reviews that pull request with the files it adds. Once it
merges, the follow-up issue brings the operator back to re-run this
skill for the pin. Watching the reviews, and fixing what they find, is
the `pr-checks` skill.

An install that replaces a review running on `pull_request_target`
gives its own pull request two reviews: the base branch's workflow runs
one, and the pull request's CI run calls the other. The publisher's
same-head check keeps the second from posting, at the cost of one model
call. Pull requests opened before the install merges carry the old CI
file, so they get no review and no `Automated Code Review` until they
merge the integration branch.
