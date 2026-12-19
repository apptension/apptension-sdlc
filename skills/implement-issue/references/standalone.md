# Standalone run

Read before step 1 when `dev-flow` did not invoke this run.

A standalone run asks at most one question before the pull request is open:
the execution method, before step 3, when a design-track plan splits into
multiple independent tasks and the harness supports subagents.
After that answer, a stop is a report, never a question: it ends the run
with what stopped it and what the human does next.

## What ends the run

- Any stop `run-preflight` or the tracker skill says.
- Step 2's two stops: no Plan handoff, no `pr-checks`.
- A step that would stop and ask, such as step 3's `Branching model` rows:
  put the question in the report.
- Step 6: a finding that blocks this issue. Stop and report it.
- Step 6: a change that turns out to be a `One-way door` under a plan with
  no rollback plan. Commit the work so far, leave the branch local, and
  report what makes it one-way. The human runs `plan-issue` again.
- Step 6: a micro change leaving its named surface, per
  [the promotion stop](#the-promotion-stop).
- Step 7: a merge conflict you cannot resolve, or red verification after
  debugging.
- Step 9: re-verification after debugging a pre-PR review fix that still
  fails step 7's verification bar.
- Step 10: a merge conflict you cannot resolve, or re-verification after
  a step 10 merge or its conflict-resolution pre-PR review fix that still
  fails step 7's verification bar.

## Asking nobody, step by step

| Step | Standalone |
|---|---|
| 6 | Same-defect findings get no question and no fix. Each stays a finding, and its Left undone line ends `(same defect as the ticket)`, also when step 9's pre-PR review found it |
| 8 | Skipped. Where the gate's first two conditions hold, Left undone reads "E2E tests: not run in an unattended implementation run" |
| 10 | Nothing filed. Each step 6 finding is one Left undone line |

## The promotion stop

On the micro track, a change leaving its named surface:

1. Commit the work so far, by step 9's commit convention, saying what it does.
2. Leave the branch local and unpushed.
3. Stop and report what left the surface.

The human then runs `plan-issue` on the ticket, then `implement-issue`,
each started by name. That run [resumes](#resuming-a-stopped-run).

## Resuming a stopped run

A ticket with a local branch from a promotion stop: the next run switches
to that branch at step 3, runs step 4 (the ticket may sit in Ready after
`plan-issue`), continues from step 6, and judges the stop's commit
against the newest Plan handoff with the rest of the change.
