# Pre-PR review

Read at step 9 on the design and direct tracks, after step 7 meets its
verification bar and step 8's additions (if any) are committed, and before
pushing. The micro track skips this sub-step.

Run one full-diff review on `git diff origin/<integration branch>...HEAD`
before pushing and opening the draft pull request. Step 7 committed the
implementation and merged `origin/<integration branch>`, and step 9
committed anything step 8 added, so `HEAD` holds the complete tree the
pull request will carry.

This review runs once per implementation pass. A later re-verification at
step 10 after a clean base-branch merge skips repeating it. A step 10
merge that resolves conflicts runs one pre-PR review on the resolved tree
after step 7's re-verification (and any step 8 E2E spec rerun when
conflict resolution changed behaviour or specs) and before the post-merge
push.

## Inputs to hand the reviewer

Gather these before starting the review:

- the diff target: `git diff origin/<integration branch>...HEAD` and
  `git log --oneline origin/<integration branch>..HEAD`;
- the ticket's title, body, and acceptance criteria;
- `REVIEW.md` at the repository root, when present;
- the repository's convention file (`CLAUDE.md`, `AGENTS.md`, or
  `GEMINI.md`) for generated paths and repository rules.

When `REVIEW.md` exists at the repository root, its focus areas,
exclusions, and severity thresholds apply on top of the review procedure
below.

## Execution ladder

Pick the first tier this session supports. When a tier fails to run or
returns unusable output, fall through to the next tier so the review still
happens.

| Tier | Mechanism | Rules |
|---|---|---|
| 1 | Read-only worker on a different model or provider | Prefer a shared workspace over a fresh clone or worktree so it reads this checkout without reinstalling dependencies. Tell the worker to edit no files, run no mutating commands, and return findings only. After it returns, check `git status` is clean; discard any unintended edits before triaging findings |
| 2 | Fresh subagent | Dispatch a read-only subagent in this session with the inputs above and the review procedure below |
| 3 | Inline self-review | Run the review procedure directly in this session |

## Review procedure

Pass these instructions to the reviewer, or follow them inline at tier 3:

1. Read `git diff origin/<integration branch>...HEAD` and
   `git log --oneline origin/<integration branch>..HEAD`.
2. Drop excluded files before reading: lock files (`*.lock`,
   `package-lock.json`), files carrying `@generated` markers or marked
   `linguist-generated` in `.gitattributes`, build output directories
   (`dist/`, `build/`, `node_modules/`), and every path the repository's
   convention file names as generated or never hand-edited.
3. For each remaining changed file, read the full file around the changed
   hunks, plus imported definitions or callers when correctness depends on
   them. Never judge hunks in isolation.
4. Check every changed file across five areas, applying `REVIEW.md` on top
   when present:
   - **Correctness and logic:** edge cases, null or empty or boundary
     inputs, error handling, concurrency, type narrowing, contract
     consistency, and whether the diff satisfies every acceptance
     criterion on the ticket.
   - **Security and safety:** injection, unvalidated boundary inputs,
     authentication or authorization checks, hardcoded secrets, and unsafe
     path or shell handling.
   - **Tests:** new code paths and failure cases covered, assertions
     proving behaviour rather than mere execution.
   - **Documentation claims:** verify every path, command, flag, and
     described mechanism in changed docs against the reviewed tree; flag
     changed lines that present a missing path, command, or mechanism as
     existing behaviour unless explicitly marked not built yet.
   - **Repository rules:** conventions in `REVIEW.md` and the repository's
     convention file.
5. Group findings into **Blocking** (actionable defects introduced or
   exposed by the diff, unmet acceptance criteria, or violations of
   `REVIEW.md`'s blocking bar) and **Non-blocking** (minor improvements,
   nits, or out-of-scope observations). Skip style preferences the linter
   enforces and speculative concerns with no concrete failure mode. Give
   each finding `path:line`, what breaks, and why it matters.

## Verify and triage the feedback

Never apply review findings blindly. If this session has a skill for
handling code review feedback, or `REVIEW.md` defines grading and deferral
rules, follow them while keeping the verification bar below. Otherwise
apply these rules directly:

1. **Verify every finding against the tree and the ticket.** Read the
   cited file and lines. Confirm the defect is real and introduced or
   exposed by this branch. Drop false positives and speculative nits with
   a one-line reason in session notes.
2. **Fix confirmed blockers in scope, and their class.** For each
   confirmed blocking finding, check whether the same defect class appears
   anywhere else in this branch's touched code and fix every instance
   together, test-first where the change is testable.
3. **Commit and re-verify.** Commit the review fixes by step 9's
   convention, then re-run step 7's verification commands, the optional
   `Verification skill` when behaviour changed, and any step 8 E2E specs
   that ran when behaviour or specs changed. Step 7's verification bar
   still holds.
4. **Record confirmed non-blocking and out-of-scope findings.** Carry each
   confirmed non-blocking or out-of-scope finding into step 10's
   `Left undone` field instead of widening the diff. An unrelated defect
   in untouched code may also join step 6's `Findings` list when it
   warrants a follow-up ticket.

Stop after this single review pass: fixing confirmed blockers and
re-verifying completes the review without starting another review loop.
Only a later step 10 merge that resolves conflicts runs a fresh review of
the resolved tree.

Done when one review pass ran through the highest available tier, every
finding was verified against the code, every confirmed blocker and its
same-class siblings in touched code are fixed, committed and re-verified
under step 7's bar, and every confirmed non-blocking finding is recorded
for step 10's `Left undone`.
