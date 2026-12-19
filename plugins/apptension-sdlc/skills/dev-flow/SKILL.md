---
name: dev-flow
description: Use when working a ticket in this repo — a GitHub issue or a Jira ticket, per the Issue tracker binding — taking it to a pull request. Covers pre-flight checks, branch naming, the design gate (when full design can be skipped), project-board or Jira status sync, verification, and the required PR body. Trigger on intent like "work issue #6", "work GA-240", "let's pick up 14", "implement this issue", "take this ticket to a PR", or a bare Jira key.
requires:
  - id: dev-flow-bindings
    label: Repo bindings recorded for agents
    area: dev-flow
    writes: true
    detect:
      heading: '### Dev flow bindings'
      in: [CLAUDE.md, AGENTS.md]
    intent: >-
      Every repo-agnostic step an agent follows has, in one place, the
      concrete values it cannot otherwise know — default branch, the
      branch feature work starts from and lands on, verification
      commands, commit convention, the project board — so agents stop
      guessing them or hard-coding them separately into each step.
  - id: e2e-scaffold
    label: End-to-end test scaffold
    area: dev-flow
    writes: true
    detect:
      path: e2e/web/playwright.config.ts
    intent: >-
      The repo has one place end-to-end specs live and one config that
      runs them, so a step that generates a spec has somewhere to put it
      and a command that runs it — rather than each issue inventing a
      layout and a runner invocation of its own. The `### E2E bindings`
      section records the setup answers this audit backs — location,
      convention, auth scheme, linter, TypeScript — in the repo's
      bindings file (`CLAUDE.md`, or `AGENTS.md` when that is the
      repo's bindings file).
  - id: project-board
    label: Project board under the repo's owner
    area: foundation
    optional: true
    detect:
      board: true
    intent: >-
      What's in progress, what's in review, and what's done is visible
      at a glance, without reading through every open issue and pull
      request to reconstruct it.
---

# Agent-driven development flow

Takes a ticket (GitHub issue or Jira ticket, per the `Issue tracker`
binding) to a pull request in one session, by running two skills in order,
then reviews the run for friction.

If `plan-issue`, `implement-issue`, `run-preflight`, `manage-github-issue`,
`manage-jira-ticket` or `log-friction` is missing from the session, stop and say
`apptension-sdlc` has to be installed in this harness.

1. Invoke `plan-issue` on the ticket, saying it runs under `dev-flow`.
   It runs its `Read the issue`, `Pre-flight`, `Board to In progress and
   self-assign` and `The design gate` steps, the gate through the human's
   approval. When
   the ticket has a current Plan handoff, it picks that plan up and
   skips the gate. A stale handoff runs the gate, as `plan-issue` says.
   Product decisions the human sends back at the gate end the run
   there, as `refine-scope`'s `Confirm product decisions` says: steps 2
   and 3 do not run.
2. Invoke `implement-issue` on the same ticket, saying it runs under
   `dev-flow`, with the plan from step 1. It asks the execution method
   for a multi-task design-track plan when the harness supports subagents,
   then runs its `Workspace` step and its steps from `Implement` through
   `Open the PR, then board to In review`, which starts `pr-checks`.
3. Invoke `log-friction` once, saying it runs under `dev-flow`, at the
   first of these in the `pr-checks` loop: the loop hands off, or the
   pull request merges. The handoff comes when the pull request is
   **settled**: one poll, or one harness monitor event, reads it
   `MERGEABLE`, green apart from inherited failures, every inline thread
   answered, with no automated round able to arrive. `pr-checks`' "Running out of work is a handoff" holds the
   signals and the commands. The loop then stops, or, when the human
   approves a `Manual review trigger`, posts it and keeps watching, as
   `pr-checks` says. `log-friction` still runs once, at the first handoff. A
   stop on the human's word, or a pull request closed without merging,
   ends the run without it.

The `PR state on open` binding decides whether the pull request opens as
a draft, the default, or ready for review. The `Auto-merge` binding
governs merging: with `Auto-merge` `off` or absent, a human merges and
takes a draft out of draft; with `Auto-merge` `on`, `pr-checks` checks
each reviewed head and arms GitHub's auto-merge when it qualifies.

A plan made in this run stays in the session, and nothing is posted to
the ticket. The acceptance criteria the gate changed are the exception:
`plan-issue` writes them into the body on the human's yes, with a new Scope
refined comment when one matched the old body.
Every question both skills ask is asked here. A micro change that leaves
its named surface goes back to `plan-issue`'s gate, then resumes at
`implement-issue`'s `Implement` on the same branch. So does a change that
turns out to be a `One-way door` under a plan with no rollback plan.

To keep the phases apart, a human runs `plan-issue` on its own, which
posts the plan to the ticket, and later `implement-issue`, which works
from that comment and asks at most the execution method before the pull
request opens.
