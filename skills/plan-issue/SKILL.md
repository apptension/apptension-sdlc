---
name: plan-issue
description: Manual skill, run when the human names it or dev-flow invokes it. Working a ticket end to end is dev-flow. Plans a ticket through the design gate, and run on its own posts the plan to the ticket for a later implement-issue run.
---

# Plan a ticket

Take a ticket through the design gate to a plan the human approved.
`implement-issue` takes that plan to a pull request. This skill only plans:
it leaves every commit and every execution skill to `implement-issue`.

## Two ways to run

The run is under `dev-flow` when `dev-flow` invokes this skill and says so,
and standalone otherwise. Standalone, read
[references/standalone.md](references/standalone.md) before step 1.

| Step | Under `dev-flow` | Standalone |
|---|---|---|
| [1](#1-read-the-issue), [2](#2-pre-flight) | Run | Run |
| [4](#4-board-to-in-progress-and-self-assign) | Run, before the gate | Skip |
| [5](#5-the-design-gate) | Run, unless [a plan already exists](#a-plan-already-exists) | Run |
| After the gate | [Keep the plan in this session](#after-the-gate) | Post the plan handoff, then move to Ready |

## 1. Read the issue

Invoke `run-preflight` with the ticket reference, phase `plan`, the run
shape (`dev-flow` or `standalone`), and whether this run moves the ticket to
In progress (yes under `dev-flow`, no standalone). It resolves the tracker
and reads the ticket through the tracker skill. If `run-preflight` or the
tracker skill is missing from the session, stop and say `apptension-sdlc`
has to be installed in this harness.

## 2. Pre-flight

`run-preflight` runs the pre-flight checks in the same call. Done when it
hands back the tracker and the ticket. A stop it raises ends the run.

### A plan already exists

Under `dev-flow` only. Invoke the tracker skill's `Find the plan handoff`.
When the ticket has one, invoke `refine-scope` to check its freshness by
`Plan handoff freshness` in its marker reference, passing any `Delegated to
the design gate` lines `run-preflight` handed back. A stale handoff counts as
none: name the ignored handoff and the newer Scope refined comment by their
URLs and creation times, or each delegated decision the handoff leaves
unanswered, then run step 4 and the design gate.

A current handoff means a standalone `plan-issue` run already planned it:
say so once and keep going, without waiting.

> This ticket already has a Plan handoff (<track>, <date>). Using it and
> skipping the design gate. Say "replan" to run the gate again.

Then run step 4, skip step 5, and keep the handoff in this session for
`implement-issue`. A "replan" answer runs step 5 as usual. No handoff:
run step 5.

## 4. Board to In progress and self-assign

Under `dev-flow` only, before the gate. Invoke the tracker skill
(`manage-github-issue` or `manage-jira-ticket`, per the tracker
`run-preflight` resolved) to `Assign to me`, then to `Move the ticket` to
`In progress`. On GitHub, use `sdlc-tools board move <ref> in-progress`,
not `gh project item-edit`: only `board move` also gives a card with no
iteration the one covering today. Done when both operations return. A stop
either raises ends the run before the gate.

## 5. The design gate

Read the files the bindings rows `Product vision` and `Code conventions`
list, on every track, micro included. A `<file>#<Heading>` value reads
that section only. A `CONVENTIONS.md` `Read when you touch` table reads
only the linked files that match what the ticket touches. The plan follows
the conventions, reusing the shared components they name, and stays inside
the vision. A row that is `unknown` or absent, or a path that does not
exist, gets one line naming `draft-vision-and-conventions`, and the run
continues. A ticket the vision rules out fails the direct-track criteria,
so it takes the design track, where
[design-track.md](references/design-track.md) puts it on the slate.

Once you know which paths the change touches, read the repo's client
overlay for them, on every track, by
[references/overlay.md](references/overlay.md): the domain briefs and why
notes that bind those paths, and the protected paths among them.

Give the ticket its [reversibility tier](#the-reversibility-tier), then
check the tracks in this order and take the first whose criteria all hold.
The default when uncertain is the design track.

| Order | Track | Takes it when | Then read |
|---|---|---|---|
| 1 | Micro | The four direct-track criteria and the four micro criteria all hold | [references/micro-track.md](references/micro-track.md) |
| 2 | Direct | The four direct-track criteria all hold | [references/direct-track.md](references/direct-track.md) |
| 3 | Design | Anything else, or you are uncertain | [references/design-track.md](references/design-track.md) |

The direct-track criteria:

- acceptance criteria are concrete enough to implement against as written:
  no "design X", no open questions;
- no new user-facing behaviour or public interface: mechanical, additive,
  or a bugfix with a known cause;
- one subsystem only: no new dependency, no new CI workflow, no schema or
  manifest-shape change;
- the change can be stated in one sentence without hedging.

The micro criteria, all required on top of those four:

- the human names the exact file or component;
- the change stays inside that named surface;
- no exported signature, prop contract, or public behaviour change;
- no new dependency.

The eight form a closed list. A change failing any of them, such as a vague
issue that names one file, is judged as a direct-track or design-track
change. **The named surface** is what the human pointed at, at that
granularity: the file they named, or the component they named and the file
it lives in. It excludes what that file imports.

The named surface also holds every **companion edit**: an edit the repo's
instructions file (`CLAUDE.md` or `AGENTS.md`) requires alongside every change
of that kind, such as a version bump and the files a generator rewrites from
it. Only that file's rule makes an edit a companion. An edit the agent judges
necessary, however small, is outside the surface.

An issue whose ask explicitly requests a design pass takes the design
track, whatever the criteria say. So does a ticket with a delegated
decision, a `Delegated to the design gate` line `run-preflight` handed
back: the design track's slate decides it.

### The reversibility tier

Every ticket gets one **reversibility tier**, on every track: how the
change is undone once it has merged. Read the rows top down and take the
first that holds. Unsure between two tiers, take the higher row.

| Tier | The change | Undo after merge |
|---|---|---|
| `One-way door` | Migrates a schema or data, which a revert leaves in place until a down migration or restore undoes it; moves an auth or billing boundary, such as who may sign in or see a record, or what is charged; or, once deployed, leaves state that a revert does not put back without more than re-running a step, such as data deleted or lost, a message sent, money moved, or a version or public identifier the merge itself publishes | Reverting the merge commit does not restore the earlier state |
| `Extends` | Changes behaviour a user, an operator or a caller can see | Reverting the merge commit restores it |
| `Composes` | Reuses existing patterns and changes no existing behaviour | Reverting the merge commit restores it |

Judge the tier by what the change does once deployed. Between the
deploy and a revert, the change runs: its code paths, and the migrations, jobs
and scripts it ships. Ask what it does in that window to stored data, messages,
money, external systems and public contracts. When the revert leaves any of it
changed or lost, and putting it back takes more than re-running a step, the
change is `One-way door`. Feature flags and backups belong in the
rollback plan, and the tier stays where this rule puts it. Examples:

- A filter that stops some events from triggering an existing alert: not
  `One-way door`.
- A version bump or changeset that a separate, gated release step publishes:
  not `One-way door`. When the merge itself publishes, it is.
- The cost of running the repo's existing CI on a pull request or its merge:
  not, on its own, a reason for `One-way door`. Any other reason still applies.
- A change to CI that makes later pull requests or merges start spending money:
  `One-way door`.
- A migration that drops a table: `One-way door`.
- Shortening a retention purge: `One-way door`.
- A change that stops saving user input it used to save: `One-way door`.

A `One-way door` ticket fails the micro and direct tracks, whatever the
eight criteria say. It takes the design track, and its plan carries the
rollback plan [design-track.md](references/design-track.md#the-rollback-plan)
defines. `Composes` and `Extends` leave the track to the criteria.

State the tier with the track's call: in the micro call line, in the direct
track's one-line call, and in the design-track plan. `implement-issue`
writes it into the pull request's `Merge danger & rollback` section.

The craft checklist is never waived: `implement-issue` runs the
product-experience craft checklist in its `Implement` step for user-facing
UI, on every track. The gate decides only whether the change needs design
and a plan before editing.

The design track puts every product decision on `refine-scope`'s `Confirm
product decisions` slate before the plan is shown, so the plan's approval
asks no product question.

Done when the track's reference file reports its own completion: the call
stated (micro), the human's confirmation (direct), or the human's explicit
approval of the plan (design).

## After the gate

On the design track, when the approved plan's **Criteria changes** list is
not empty, first invoke `refine-scope`'s `Write approved criteria` with the
ticket, the run shape, that list and the Product decisions lines behind it.
It runs before anything below, so the body states the approved criteria
before `implement-issue` starts, or before it resumes at `Implement` after
a promotion, and before a Plan handoff is posted.
A Hard stop it reports ends the run. Any other stop goes to the human, and
the run goes on with the body as written.

| Run shape | What happens |
|---|---|
| Under `dev-flow` | Keep the plan (the call, the approved text, the spec and plan, or the Plan handoff found at step 2) and its reversibility tier in this session and return to `dev-flow`, which invokes `implement-issue`. After a micro-track promotion, the run resumes at `implement-issue`'s `Implement` on the existing branch |
| Standalone | Post the plan handoff, move the ticket to Ready and stop, per [references/standalone.md](references/standalone.md) |
