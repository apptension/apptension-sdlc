---
name: implement-issue
description: Manual skill, run when the human names it or dev-flow invokes it. Working a ticket end to end is dev-flow. Takes a ticket's plan to a draft PR, and run on its own asks at most one question, the execution method, then nothing until the PR is open.
---

# Implement a ticket

Take a ticket's approved plan to a draft pull request. Every concrete
value (integration branch, verification commands, commit convention) comes
from the repo's "Dev flow bindings" section in `CLAUDE.md` or `AGENTS.md`,
read under the bindings rules `run-preflight` applies.

**The tracker skill** is `manage-github-issue` or `manage-jira-ticket`, per
the tracker `run-preflight` resolved for this ticket.

## Two ways to run

Under `dev-flow` when `dev-flow` invokes this skill and says so: run
[the execution method](#the-execution-method), step 3, and steps 6 to 10.
Otherwise the run is standalone, started by name: run steps 1 and 2, the
execution method, steps 3 and 4, and steps 6 to 10. Read
[references/standalone.md](references/standalone.md) before step 1.

## The plan

| Source | When |
|---|---|
| This session | `plan-issue` ran its gate in this session: the plan it approved and its track |
| The ticket's Plan handoff | Every other case: `plan-issue` picked up an existing handoff under `dev-flow`, or step 2 found it standalone. Read [references/plan-handoff.md](references/plan-handoff.md) |

## 1. Read the issue

Standalone only. Invoke `run-preflight` with the ticket reference, phase
`implement`, run shape `standalone`, and that this run performs step 4. It
resolves the tracker, reads the ticket through the tracker skill, runs step
2's shared checks in the same pass, and says any stop itself. If
`run-preflight` or the tracker skill is missing from the session, stop and
say `apptension-sdlc` has to be installed in this harness.

Done when `run-preflight` hands back the tracker, the ticket and the mode.
Under `dev-flow`, all three come from `plan-issue`'s run in this session.

## 2. Pre-flight

Standalone only. After `run-preflight` returns, and before any branch:

1. Invoke the tracker skill's `Find the plan handoff`. None found: stop.

   > No plan handoff on this ticket. Run `plan-issue` on it first.

2. Invoke `refine-scope` to check the handoff by `Plan handoff freshness`
   in its marker reference. A stale handoff stops the run. Name the
   handoff and the newer Scope refined comment by their URLs and creation
   times, and say to run `plan-issue` first.

3. Check the `pr-checks` skill is in the session's skill listing. Missing:
   stop before step 3 and say `apptension-sdlc` has to be installed in this
   harness.

Done when the handoff is current and `pr-checks` is available.

## The execution method

Runs before step 3 when both hold:

- the plan came from `superpowers:writing-plans`: the design track, full
  mode, architectural;
- this run's mode is full.

Every other run skips this section. Other plans hold no task plan for an
execution skill to run, and reduced mode runs the plan inline per
[references/reduced-mode.md](references/reduced-mode.md).

Ask once, and wait for the answer:

> The plan is ready. Run it with subagent-driven development (a fresh
> subagent per task, reviewed between tasks) or inline in this session
> (`executing-plans`)? (subagent / inline)

Step 6 runs the plan under the answer: `superpowers:subagent-driven-development`
or `superpowers:executing-plans`. Tell the skill to end its result with a
**Deferred minors** list: every Minor finding its final review deferred, one
line each with `path:line`, or `none`. Step 6 re-grades from that list. Done
when the human has answered.

## 3. Workspace

Read [references/workspace.md](references/workspace.md) and follow it in
order: resolve the integration branch from the bindings' `Branching model`
row, prune merged worktrees unless the session runs in a borrowed worktree,
cut the branch off `origin/<integration branch>` with `--no-track`, then add
ignore rules for the planning working files.

Name the branch `<type>/<slug>`. `<type>` is the work's commit type (`feat`,
`fix`, `docs`, `chore`, `refactor`, `ci`, `test`); `<slug>` derives from the
issue title. A Jira ticket adds its key, `feat/GA-240-stale-identity-after-deletion`,
so Jira links the branch. A GitHub issue reached under a Jira tracker has no
key and gets plain `<type>/<slug>`.

Done when the checkout is on the issue's branch and the ignore check printed
nothing or you named the lines you added.

## 4. Board to In progress and self-assign

Standalone only, before the first edit. Invoke the tracker skill's
`Assign to me`, then its `Move the ticket` to `In progress`. The tracker
skill carries every skip, announcement and stop. Under `dev-flow`,
`plan-issue` did both before the gate. Done when both operations returned.

## 6. Implement

Read the repo's bindings file (`CLAUDE.md` or `AGENTS.md`) before editing
and follow its rules on generated files, version bumps and layout. When this
session has not read them yet, also read the files its `Product vision` and
`Code conventions` rows list. A `<file>#<Heading>` value reads that
section only. A `CONVENTIONS.md` `Read when you touch` table reads only
the linked files matching what the change touches. An `unknown` or absent
row, or a missing path, gets one line naming
`draft-vision-and-conventions`, and the run continues.

Read a reference when its condition holds:

| Condition | Read |
|---|---|
| The change touches user-facing UI files | [references/ui-craft.md](references/ui-craft.md) |
| The track is micro | [references/micro-track.md](references/micro-track.md) |
| The mode is reduced | [references/reduced-mode.md](references/reduced-mode.md) |

Use `superpowers:test-driven-development` wherever the change is testable.
This bar holds on all three tracks.

- **Testable**: some automated check could observe the change fail (a
  return value, a rendered state, a generated artifact, an exit code).
  Write the test.
- **Not testable**: the only difference is visual (spacing, alignment,
  colour, ordering within one surface), or behaviour is unchanged by
  construction. Write a **QA note** under **Experience**: what you checked,
  how, at what viewport and theme, as observed ("checked at 360×640, light
  and dark; the cards no longer overlap at the breakpoint"). It replaces a
  test, never verification.

### Deferred minors

Runs when the execution skill ran, the bindings name a reviewer, and their
`Automated review blocks merge` row reads `yes`. A reviewer is named by an
`Automated reviewer` row reading `claude` or `codex`, or by a `Manual review
trigger` row, whose bot answers a comment. Under that policy the reviewer
files each deferred minor on a
changed line as an inline finding, and the pull request cannot merge until
its thread is resolved. `pr-checks` works all of a review's findings in one
feedback round, which costs another CI and review round. Fixing them before
the PR opens saves that round.

Read the **Deferred minors** list the execution skill ended its result with.
A result without that list: collect every Minor its final review deferred
from its final message or its ledger, and say once that the list was
missing. `none`, or nothing deferred, ends the step. Commit any uncommitted
work by step 9's convention, without pushing, so the branch's diff holds
every change. Then re-grade each deferred minor against that diff,
`git diff origin/<integration branch>...HEAD`:

| The minor | Do |
|---|---|
| Points at a line the diff adds or changes, and its fix is one test plus a few lines of code, with no new dependency | Fix it now under `superpowers:test-driven-development`: the test goes red on the minor, then green |
| Anything else | Keep it deferred, for step 10's Left undone |

Any other case leaves every minor deferred: no reviewer named, or a
blocks-merge row that reads `no` or `unknown`, or is absent. A human
reviewer reads it in Left undone. The automated reviewer reads the diff, not
the PR body, so it can still file such a minor; with findings advisory,
`pr-checks` answers that thread with the Left undone line and no fix round.

### Findings

Collect problems this issue never asked about, one line each: `path:line`
and what breaks. Step 10 offers the list once. Nothing reaches the tracker
before then, and filing needs the human's approval per `issue-authoring`.

A finding that blocks this issue: raise it now. Under `dev-flow`, tell the
human; standalone, per [references/standalone.md](references/standalone.md).

Done when every acceptance criterion has a passing test or a QA note, and
every deferred minor is fixed or kept for Left undone.

## 7. Verify

Verify the tree the pull request will carry, so verification runs once.
First commit any uncommitted work by step 9's convention, without pushing,
so the merge never meets uncommitted changes. When `git status` shows
nothing to commit, skip the commit. Then merge the integration branch in:

```bash
git fetch origin
git merge origin/<integration branch>
```

| Result | Do |
|---|---|
| `Already up to date` or a clean merge commit | Verify |
| Conflict | Resolve all, commit the merge, verify |
| Conflict you cannot resolve | `git merge --abort`, report the conflicting paths, stop and ask |

Merge, never rebase, and never force-push.

When the change adds an input to a skill (an argument, a binding row, a
front-matter field, a file the skill reads), **trace** it through each skill
that consumes it, before any verification command runs. Take one example
invocation that uses the input and walk it through every step of that skill,
top to bottom. Note per step how it handles the input: reads it, passes it
on, or has no use for it. A step that needs the input and ignores it, or
reads it wrong, is a gap: fix it, then trace again from the top. Write one
line per step, in the `command → result` shape step 10's **Verification**
takes:

```
trace <skill> <input>, step <n>   → reads it | passes it on | no use
```

Run the bindings' verification commands and read the output. A failure
goes to `superpowers:systematic-debugging`. **No PR opens on red**, with
one exception.

An **environment-caused red** is a red the host causes, not the change. The
draft PR may open on one when all four hold:

- every failing test sits in a file the branch does not touch;
- the failure set changes between two full runs;
- a rerun of each failure set on its own passes;
- the run records the host's load (`uptime`, or the runner's equivalent)
  or another environmental signal at the time of the failures.

One failure in a touched file fails the bar, and the run stays on the
debugging path. A red that meets the bar goes into **Verification** in
step 10, and CI's run of the same suite decides: `pr-checks` reads a red
there as a real failure. A CI run that skips that suite, by a path filter or
an affected-files check, decides nothing, and the red stays unresolved.

On the micro track, read [references/micro-track.md](references/micro-track.md)
first: it states which commands the touched paths bind. In reduced mode, read
[references/reduced-mode.md](references/reduced-mode.md): it states the
debugging discipline that replaces the skill.

If the optional `Verification skill` binding names a project-local
`SKILL.md`, drive the behaviour this change touches by its instructions, on
top of every `Verification` row command, and record the mapped features
exercised and surviving evidence with the results. A missing, unreadable or
out-of-repository path is a verification problem to resolve, not a skip.
An absent or `unknown` row: run the commands only. E2E suite authoring stays
with `apptension-e2e-testing`; live proof reuses existing project tools.

When step 8's gate holds and this step drove the running app in a browser,
record each clicked path as a recipe per
[references/recipe.md](references/recipe.md) and hold it for step 8.

When UI files changed, affirm the craft checklist from
[references/ui-craft.md](references/ui-craft.md) under **Experience**.

Done when every command is green and its output read, or its only red
meets the environment-caused bar above, and every new skill input's trace
has a note for each consuming step and no open gap.

## 8. E2E tests

The `apptension-e2e-testing` plugin is optional. Without it, skip; the flow
continues under any `E2E` row value.

Run this step when all three hold:

- the bindings file's `### E2E bindings` `Location` has a Playwright config
  on disk, in an extension `e2e-setup` accepts (`.ts`, `.js`, `.mjs`,
  `.cjs`), whatever the `E2E` row reads;
- the track is not micro;
- the run is not standalone.

Otherwise skip silently. A standalone run meeting the first two records its
Left undone line per [references/standalone.md](references/standalone.md).
One skip speaks: when no suite is bound and the `E2E` row names a spec dir,
an earlier setup's record of a suite, say once "`### E2E bindings` binds no
suite, so this issue gets no E2E tests. The `E2E` row names `<the row's
value>`. Run `e2e-setup` to bind that suite, with the directory holding its
Playwright config as the location." and skip.

The step runs against the suite at that `Location`. `<spec dir>` is its
config's `testDir`, resolved from `<Location>` as Playwright resolves it, or
`<Location>/specs` when that `testDir` is at or above `<Location>`, `.`
included, is an expression such as `join(__dirname, 'tests')`, which
`generate` reads only as a string literal, or the config names none. A
`testDir` resolving outside the
repository root gives no spec dir: say once "`<config path>` sets `testDir`
outside the repository root, so this issue gets no E2E tests.", record "E2E
tests — skipped, `testDir` outside the repository" on the PR body's
**Left undone** line, and skip the rest of the step.

Once per issue, before anything else in this step, ask:

> This issue has E2E set up (`<spec dir>`) and isn't on the micro track.
> Write end-to-end tests for it? (yes / no, default no)

`no` skips the rest of the step, discards step 7's recipes and writes
nothing; record "E2E tests — skipped, human declined" on the PR body's
**Left undone** line. `yes`: deliver step 7's recipes per
[references/recipe.md](references/recipe.md), then read
[references/e2e.md](references/e2e.md) and follow it.

Done when the step is skipped, declined, or `e2e.md` reaches its end.

## 9. Commit and push

Commit what step 8 added after step 7's commit, if anything. Conventional
Commits, one logical change per commit:

```bash
git commit -m "feat(scope): what changed"
```

When `git status` shows nothing to commit, skip the commit. The subject is
pure Conventional Commits on any tracker; the ticket reference lives in
the PR body.

### Pre-PR review

Runs once on the design and direct tracks, after step 7's verification bar
is met and step 8's additions are committed, and before pushing; micro
skips it. Read [references/pre-pr-review.md](references/pre-pr-review.md)
and run one full-diff review of `git diff origin/<integration branch>...HEAD`,
layering `REVIEW.md` at the repo root when present. Verify every finding
before acting on it, fix confirmed blockers and their same-class siblings
test-first, commit, re-run step 7's verification commands (and any step 8
E2E specs when behaviour or specs changed), and carry confirmed non-blocking
findings into step 10's `Left undone`.

Then push the branch:

```bash
git push -u origin HEAD
```

Done when any step 8 additions are committed, on the design and direct
tracks the pre-PR review has completed with every confirmed blocker fixed,
committed and re-verified, and the branch is pushed.

## 10. Draft PR, then board to In review

First, confirm the branch still merges cleanly into the integration
branch. Step 7 merged it, so this usually reads `Already up to date`. The
other rows cover a base that moved after step 7:

```bash
git fetch origin
git merge origin/<integration branch>
```

| Result | Do |
|---|---|
| `Already up to date` | Pass |
| Clean merge commit | Rerun step 7 on the merged tree, push, go on |
| Conflict | No draft PR while it stands. Resolve all, commit the merge, rerun step 7 (and any step 8 E2E specs that ran when conflict resolution changed behaviour or specs), run step 9's pre-PR review on the design and direct tracks, push, go on |
| Conflict you cannot resolve | `git merge --abort`, report the conflicting paths, stop and ask |

Merge, never rebase, and never force-push.

Then the findings. Standalone: per
[references/standalone.md](references/standalone.md). Under `dev-flow`,
before the PR opens, show the human every step 6 finding at once, one line
each, in the order found:

```
Found along the way, none of it filed:
  1. `src/config.ts:88` — `timeout` is read as seconds, but every caller
     passes milliseconds.
  2. `docs/setup.md:12` — names a `make seed` target the Makefile lacks.

File any of these? (numbers to file, or none)
```

A picked number starts drafting: write the finding up in full (title,
body, label) and put it before the human per `issue-authoring`'s gate, a
second yes. An answer of `none` files nothing. Skipped findings go into Left
undone as collected. Approved ones are filed now, before the PR exists, and
noted next to Left undone once it opens.

Write the body per [references/pr-body.md](references/pr-body.md), which
picks its structure and decides the Agent context comment. The body must
carry every field below, whatever the structure's source:

| Field | Content |
|---|---|
| Ticket reference | What the tracker skill's `Ticket reference for a pull request` returns |
| Summary | What changed and why, ≤ 3 sentences |
| Design decision | Design track, full mode, architectural: the design in ≤ 2 sentences plus the spec reference: its local path, and in a standalone run a link to the Plan handoff comment, which a reviewer can open. Full mode bounded, or reduced mode: the two sentences only. Direct track: why it met all four criteria. Micro track: the named surface, and whether promotion fired |
| Product decisions | Every line of the plan's **Product decisions** list, as `question → answer`, one line each, so the scope owner sees what was decided at the design gate. "None" when the plan has none |
| Experience | UI changes: states, imagery (or no-art), motion/a11y notes, 360×640 / theme checks. Otherwise "N/A — no user-facing UI" |
| Verification | `command → result` lines, no prose, per `superpowers:verification-before-completion` where available. An environment-caused red from step 7 adds the failure count of each full run, each failure set's rerun result, and the environmental signal |
| Left undone | Deferred or out-of-scope work, every deferred minor step 6 kept, every confirmed non-blocking finding step 9's pre-PR review deferred, every step 6 finding the human did not file, and a `Filed:` line per approved one (`#N` under GitHub, the full ticket URL under Jira), or "Nothing" |

The title stays pure Conventional Commits, with no ticket key. Write the
prose by `issue-authoring`'s Style rules (active voice, one name per thing,
one idea per sentence, plain words in the ASD-STE100 spirit).

Mark the issue Done or close it only when every acceptance criterion is
met **or** explicitly deferred. A deferred criterion goes to **Left
undone**, naming what was dropped and why. A follow-up issue for it is filed
only where the human approved that issue.

```bash
gh pr create --draft --base <integration branch> \
  --title "feat(scope): what changed" --body-file <path>
```

Always pass `--base` with step 3's integration branch, even when redundant.
Post the Agent context comment now if you decided on one.

Invoke the tracker skill's `Move the ticket` to `In review`. Then start the
`pr-checks` skill's monitor loop in this same session and run it to CI's
verdict. The PR stays in draft; a human takes it out.

Done when `pr-checks` reports CI's verdict.

## After the PR

Covered elsewhere:

- CI and review run; this session watches and fixes via `pr-checks`.
- A human merges. Under GitHub the closing keyword closes the issue and the
  card moves to Done; under Jira the client's integration or a human moves
  the ticket.
- Release and changelog.

Not part of this flow: auto-merge and any automatic ready-for-review flip.
