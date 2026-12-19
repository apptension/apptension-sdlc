---
name: implement-issue
description: Manual skill, run when the human names it or dev-flow invokes it. Working a ticket end to end is dev-flow. Takes a ticket's plan to a pull request, and run on its own asks at most one question, the execution method, then nothing until the PR is open.
---

# Implement a ticket

Take a ticket's approved plan to a pull request. Every concrete
value (integration branch, verification commands, commit convention) comes
from the bindings `run-preflight` read with `sdlc-tools bindings`, under the
bindings rules it applies.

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
| This session | `plan-issue` ran its gate in this session: the plan it approved, its track and its reversibility tier |
| The ticket's Plan handoff | Every other case: `plan-issue` picked up an existing handoff under `dev-flow`, or step 2 found it standalone. Read [references/plan-handoff.md](references/plan-handoff.md) |

## 1. Read the issue

Standalone only. Invoke `run-preflight` with the ticket reference, phase
`implement`, run shape `standalone`, and that this run moves the ticket to
In progress. It
resolves the tracker, reads the ticket through the tracker skill, runs step
2's shared checks in the same pass, and says any stop itself. If
`run-preflight` or the tracker skill is missing from the session, stop and
say `apptension-sdlc` has to be installed in this harness.

Done when `run-preflight` hands back the tracker and the ticket.
Under `dev-flow`, both come from `plan-issue`'s run in this session.

## 2. Pre-flight

Standalone only. After `run-preflight` returns, and before any branch:

1. Invoke the tracker skill's `Find the plan handoff`. None found: stop.

   > No plan handoff on this ticket. Run `plan-issue` on it first.

2. Invoke `refine-scope` to check the handoff by `Plan handoff freshness`
   in its marker reference, passing any `Delegated to the design gate`
   lines `run-preflight` handed back. A stale handoff stops the run. Name
   the handoff and the newer Scope refined comment by their URLs and
   creation times, or each delegated decision the handoff leaves
   unanswered, and say to run `plan-issue` first.

3. Check the `pr-checks` skill is in the session's skill listing. Missing:
   stop before step 3 and say `apptension-sdlc` has to be installed in this
   harness.

Done when the handoff is current and `pr-checks` is available.

## The execution method

Runs before step 3 when both hold:

- the track is design and the approved plan splits into multiple
  independent tasks;
- the harness supports subagent execution.

Every other run skips this section and runs the approved plan inline,
task by task.

Ask once, and wait for the answer:

> The plan has multiple tasks. Run it with subagents (a fresh subagent per
> task, reviewed between tasks) or inline in this session? (subagent / inline)

Step 6 runs the plan under the answer, using a matching execution skill in
the session when present or following the chosen approach directly. When a
subagent execution pass runs a task review, tell it to end its result with
a **Deferred minors** list: every Minor finding its review deferred, one
line each with `path:line`, or `none`. Step 6 re-grades from that list.
Done when the human has answered.

## 3. Workspace

Read [references/workspace.md](references/workspace.md) and follow it in
order: resolve the integration branch from the bindings' `Branching model`
row, prune merged worktrees unless the session runs in a borrowed worktree,
cut the branch off `origin/<integration branch>` with `--no-track` or keep
the borrowed worktree's branch as its `Cut the branch` table says, then add
ignore rules for the planning working files.

Name a branch you cut `<type>/<slug>`. `<type>` is the work's commit type
(`feat`, `fix`, `docs`, `chore`, `refactor`, `ci`, `test`); `<slug>` derives
from the issue title. A Jira ticket adds its key, `feat/GA-240-stale-identity-after-deletion`,
so Jira links the branch. A GitHub issue reached under a Jira tracker has no
key and gets plain `<type>/<slug>`.

Done when the checkout is on the issue's branch, cut or kept, and the
ignore check printed nothing or you named the lines you added.

## 4. Board to In progress and self-assign

Standalone only, before the first edit. Invoke the tracker skill's
`Assign to me`, then its `Move the ticket` to `In progress`. On GitHub,
use `sdlc-tools board move <ref> in-progress`, not `gh project item-edit`:
only `board move` also gives a card with no iteration the one covering
today. The tracker skill carries every skip, announcement and stop. Under
`dev-flow`, `plan-issue` did both before the gate. Done when both operations returned.

## 6. Implement

Read the repo's instructions file (`CLAUDE.md` or `AGENTS.md`) before
editing and follow its rules on generated files, version bumps and layout. When this
session has not read them yet, also read the files its `Product vision` and
`Code conventions` rows list. A `<file>#<Heading>` value reads that
section only. A `CONVENTIONS.md` `Read when you touch` table reads only
the linked files matching what the change touches. An `unknown` or absent
row, or a missing path, gets one line naming
`draft-vision-and-conventions`, and the run continues.

Before the first edit, and again when the change reaches a path the plan
did not name, read the repo's client overlay for the paths you touch by
[references/overlay.md](references/overlay.md).

Read a reference when its condition holds:

| Condition | Read |
|---|---|
| The change touches user-facing UI files | [references/ui-craft.md](references/ui-craft.md) |
| The track is micro | [references/micro-track.md](references/micro-track.md) |

On the design track, when the selected execution skill expects a plan file
on disk and no file exists yet (whether the plan came from `dev-flow` in
this session or from a Plan handoff, including when a tracked `Specs and
plans` binding held off file writes during planning), write the approved
plan (and any written spec) under the repo's `Specs and plans` paths (or
`docs/specs/<YYYY-MM-DD>-<slug>-design.md` and
`docs/plans/<YYYY-MM-DD>-<slug>.md` when that row is absent or `unknown`).
When `Specs and plans` is absent, `unknown`, or untracked, apply step 3's
`.gitignore` check to those directories so the working files stay
untracked; when `Specs and plans` marks them tracked, leave them tracked
on the branch.

Work test-first wherever the change is testable: write the failing test,
run it and watch it fail, then write the smallest code that passes. Follow
a TDD skill in the session when present. This bar holds on all three
tracks.

- **Testable**: some automated check could observe the change fail (a
  return value, a rendered state, a generated artifact, an exit code).
  Write the test.
- **Not testable**: the only difference is visual (spacing, alignment,
  colour, ordering within one surface), or behaviour is unchanged by
  construction. Write a **QA note** under **Experience**: what you checked,
  how, at what viewport and theme, as observed ("checked at 360×640, light
  and dark; the cards no longer overlap at the breakpoint"). It replaces a
  test, never verification.

The plan states a reversibility tier (`plan-issue`'s `The reversibility
tier`). A change that turns out to be a `One-way door` under a plan with no
rollback plan goes back for one before any more of it is written: a schema
or data migration, a moved auth or billing boundary, or a side effect a
revert leaves behind. Keep the branch and the diff. Under `dev-flow`,
return to `plan-issue`'s design gate with the change as it stands, then
resume here on the same branch. Standalone, stop and report per
[references/standalone.md](references/standalone.md).

### Deferred minors

Runs when a subagent execution pass ran and returned deferred minors, the
bindings name a reviewer, and their `Automated review blocks merge` row
reads `yes`. A reviewer is named by an `Automated reviewer` row reading
`claude` or `codex`, or by a `Manual review trigger` row, whose bot
answers a comment. Under that policy the reviewer files each deferred
minor on a changed line as an inline finding, and the pull request cannot
merge until its thread is resolved. `pr-checks` works all of a review's
findings in one feedback round, which costs another CI and review round.
Fixing them before the PR opens saves that round.

Read the **Deferred minors** list the subagent execution pass ended its
result with. A result without that list: collect every Minor its review
deferred from its final message or its ledger, and say once that the list
was missing. `none`, or nothing deferred, ends the step. Commit any
uncommitted work by step 9's convention, without pushing, so the branch's
diff holds every change. Then re-grade each deferred minor against that
diff, `git diff origin/<integration branch>...HEAD`:

| The minor | Do |
|---|---|
| Points at a line the diff adds or changes, and its fix is one test plus a few lines of code, with no new dependency | Fix it now test-first: the test goes red on the minor, then green |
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

### Same-defect findings

A **same-defect finding** is another instance of the ticket's own defect:
it breaks the same rule the ticket fixes, in a file in the same package,
module or directory as a file the plan changes. A finding that breaks
another rule, or sits outside those places, is an ordinary finding. On the
micro track, a same-defect finding outside the named surface is an
ordinary finding too, since fixing it would promote the change.

Under `dev-flow`, once the ticket's own fix is done and before step 7, ask
once about every same-defect finding, one line each with its `path:line`:

```
These break the same rule this ticket fixes:
  1. `scripts/evals/report.mjs:14` — reads cases from a fixed path and
     ignores `EVAL_CASES_DIR`.

Fix each in this PR, or leave it with the other findings?
(fix / leave per number, e.g. "1 fix")
```

| Answer | Do |
|---|---|
| `fix` | Fix it test-first, as the ticket's own defect, and take it off the findings list. The PR body's Summary names the fixed instances in one sentence |
| `leave` | It stays in the findings list, and step 10 offers it with the rest |

With no same-defect finding, skip the question. An instance found after
the question, such as by step 9's pre-PR review, is an ordinary finding.
Standalone, the run asks nothing, and each one stays a finding, per
[references/standalone.md](references/standalone.md).

Done when every acceptance criterion has a passing test or a QA note, every
deferred minor is fixed or kept for Left undone, and under `dev-flow` every
same-defect finding is fixed or left.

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

Merge, never rebase, and never force-push. This merge, and step 10's
merge when the integration branch has moved since, bring it in before the
pull request opens. After the pull request opens, `pr-checks`' `Base sync`
decides when it comes in again.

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

Run the bindings' verification commands and read the output. When `.ai/sdlc/overlay.yaml`
declares `evidence:`, run each configured command through
`sdlc-tools evidence record verification` per [references/evidence.md](references/evidence.md)
and keep its `summaryLine` for step 10's **Verification** field. When its
`evidence` declares a gate key, run the phases in that reference's gated
order: publish-blocking phases first, merge-blocking steps started as it
says. On failure,
find the root cause before writing a fix: read the failure, form one
hypothesis, test it, and change code only once the cause is known. Follow
a systematic-debugging skill in the session when present. **No PR opens on
red**, with one exception.

An **environment-caused red** is a red the host causes, not the change. The
pull request may open on one when all four hold:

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
In a repository whose `.ai/sdlc/overlay.yaml` declares `evidence:`, every
non-zero `evidence record verification` run stays `blocked` and `pr evidence`
does not auto-clear an environment-caused red; the configured command must
pass on rerun or be escalated to the human.

On the micro track, read [references/micro-track.md](references/micro-track.md)
first: it states which commands the touched paths bind.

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
meets the environment-caused bar above outside opted-in `evidence:` mode
(in the gated order, every publish-blocking phase),
and every new skill input's trace has a note for each consuming step and
no open gap.

## 8. E2E tests

The `apptension-e2e-testing` plugin is optional. Without it, skip; the flow
continues under any `E2E` row value.

Read the E2E bindings with `T` the `tools/sdlc-tools` beside this
`SKILL.md`:

```text
uv run --project "$T" sdlc-tools bindings --section "E2E bindings"
```

Run this step when all three hold:

- the `Location` row it prints has a Playwright config on disk, in an
  extension `e2e-setup` accepts (`.ts`, `.js`, `.mjs`, `.cjs`), whatever
  the `E2E` row reads;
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

Commit what step 8 added after step 7's commit, if anything, one logical
change per commit. Every commit this skill makes follows the **commit
convention**, the `Commit convention` binding. When that row reads
Conventional Commits, or is absent or `unknown`, the subject is
`type(scope): summary` with no ticket key, on any tracker:

```bash
git commit -m "feat(scope): what changed"
```

Any other convention: write the subject as the row describes it. The
ticket reference lives in the PR body unless the row puts it in the
subject. When `git status` shows nothing to commit, skip the commit.

### Pre-PR review

Runs once on the design and direct tracks, after step 7's verification bar
is met and step 8's additions are committed, and before pushing; micro
skips it. When the overlay's `evidence` section is declared, it runs on
exactly the tracks `evidence.review.tracks` lists (`direct` and `design`
by default) and skips every other track. With
`evidence.review.blocks: merge`, it starts and lands per the gated order in
[references/evidence.md](references/evidence.md) and holds no push. Read [references/pre-pr-review.md](references/pre-pr-review.md):
build a review request for `git diff origin/<integration branch>...HEAD`,
hand it to the review skill (the bindings' optional `Code review skill`
row, else `review-change`), then fix the Blocking findings it returns and
their same-class siblings test-first, commit, re-run step 7's verification
commands (and any step 8 E2E specs when behaviour or specs changed), carry
each dropped Blocking finding and its reason into step 10's Agent context
comment, and carry Non-blocking findings into step 10's `Left undone`. An
unapproved protected path stays Blocking whatever the review skill returns.

Then push the branch:

When `.ai/sdlc/overlay.yaml` declares `evidence:`, record the completed pre-PR
review and run `sdlc-tools pr evidence` per
[references/evidence.md](references/evidence.md) before pushing.

```bash
git push -u origin HEAD
```

Done when any step 8 additions are committed, on each track it covers the
pre-PR review has completed with every confirmed blocker fixed, committed
and re-verified (or, blocking merge only, is running or held for step 10),
and the branch is pushed.

## 10. Open the PR, then board to In review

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
| Conflict | No PR while it stands. Resolve all, commit the merge, rerun step 7 (and any step 8 E2E specs that ran when conflict resolution changed behaviour or specs), run step 9's pre-PR review on the design and direct tracks, push, go on |
| Conflict you cannot resolve | `git merge --abort`, report the conflicting paths, stop and ask |

Merge, never rebase, and never force-push.

Then the findings. Standalone: per
[references/standalone.md](references/standalone.md). Under `dev-flow`,
before the PR opens, check each step 6 finding for **open work**, an open
issue or pull request already on it, per
[references/open-work.md](references/open-work.md). Then show the human
every finding at once, one line each, in the order found, with its open
work on the line below:

```
Found along the way, none of it filed:
  1. `src/config.ts:88` — `timeout` is read as seconds, but every caller
     passes milliseconds.
  2. `tools/evals/test/checkout.test.mjs:41` — fails with `ENOBUFS` on
     `main`.
     Already tracked in #998 (open pull request).
  3. `docs/setup.md:12` — names a `make seed` target the Makefile lacks.
     Open work unknown: <the search's error>.

File any of these? (numbers to file, or none)
```

A picked number with open work offers a comment on that issue or pull
request in place of a new issue, per
[references/open-work.md](references/open-work.md). Any other picked
number starts drafting: write the finding up in full (title, body, label)
and put it before the human per `issue-authoring`'s gate, a second yes. An
answer of `none` files nothing. Skipped findings go into Left undone as
collected, each with its `Already tracked in` line when it has one. Approved
ones are filed or commented on now, before the PR exists, and noted next to
Left undone once it opens.

Write the body per [references/pr-body.md](references/pr-body.md), which
picks its structure and decides the Agent context comment. The body must
carry every field below, whatever the structure's source:

| Field | Content |
|---|---|
| Ticket reference | What the tracker skill's `Ticket reference for a pull request` returns |
| Summary | What changed and why, ≤ 3 sentences |
| System diff | What the change touches, broad to narrow: the Map, the Parts and the collapsed Files, built from `sdlc-tools system-diff` per [references/pr-body.md](references/pr-body.md#system-diff) |
| Design decision | Design track: the design in ≤ 2 sentences, plus the local spec path when one was written and, in a standalone run, a link to the Plan handoff comment so a reviewer can open it. Direct track: why it met all four criteria. Micro track: the named surface, and whether promotion fired |
| Product decisions | Every line of the plan's **Product decisions** list, as `question → answer`, one line each, so the scope owner sees what was decided at the design gate. "None" when the plan has none |
| Experience | UI changes: states, imagery (or no-art), motion/a11y notes, 360×640 / theme checks. Otherwise "N/A — no user-facing UI" |
| Verification | `command → result` lines from commands actually run in this session, no prose. Follow a verification-evidence skill in the session when present. An environment-caused red from step 7 adds the failure count of each full run, each failure set's rerun result, and the environmental signal. In the gated order, one `→ pending on <sha12>` line per unfinished merge-blocking step, per [references/evidence.md](references/evidence.md#pending-lines) |
| Merge danger & rollback | The plan's reversibility tier, what could break unnoticed after merge, and how to undo the change: one line for `Composes` and `Extends`, the plan's four-part rollback plan for `One-way door`. See [references/pr-body.md](references/pr-body.md#merge-danger--rollback) |
| Left undone | Deferred or out-of-scope work, every deferred minor step 6 kept, every confirmed non-blocking finding step 9's pre-PR review deferred, every step 6 finding the human did not file or comment on, a `Filed:` line per approved one (`#N` under GitHub, the full ticket URL under Jira) and a `Commented on:` line per approved comment, in the same form as `Filed:`, or "Nothing" |
| Overlay sections | Each `prSections` entry [references/overlay.md](references/overlay.md) returned, as its own section after Left undone, filled per its `guidance`. None when the repo has no overlay or no `pr_sections` |
| Provenance | The line `sdlc-tools provenance` prints, as the body's last line, so a metric can group pull requests by plugin release and bindings. See [references/pr-body.md](references/pr-body.md#provenance) |

The title follows step 9's commit convention: `type(scope): summary` with
no ticket key under Conventional Commits or an absent or `unknown` row,
otherwise the subject shape the row describes. Write the
prose by `issue-authoring`'s Style rules (active voice, one name per thing,
one idea per sentence, plain words in the ASD-STE100 spirit).

Mark the issue Done or close it only when every acceptance criterion is
met **or** explicitly deferred. A deferred criterion goes to **Left
undone**, naming what was dropped and why. A follow-up issue for it is filed
only where the human approved that issue.

When `.ai/sdlc/overlay.yaml` declares `evidence:`, run `sdlc-tools pr evidence`
per [references/evidence.md](references/evidence.md) against the draft body
file before `gh pr create`.

```bash
gh pr create --draft --base <integration branch> \
  --title "<title>" --body-file <path>
```

The `policy.prStateOnOpen` value `sdlc-tools bindings` prints sets the
PR's state. `draft`, the default, keeps `--draft`. `ready` drops it, and
the PR opens ready for review. Always pass `--base` with step 3's
integration branch, even when redundant. Post the Agent context comment
now if the body carries its marker. In the gated order, start each
merge-blocking step held for this point now.

Then the ticket's In review move, by the `policy.inReviewMove` value:

| `policy.inReviewMove` | Do |
|---|---|
| `agent`, the default | Invoke the tracker skill's `Move the ticket` to `In review`. On GitHub, use `sdlc-tools board move <ref> in-review`, not `gh project item-edit` |
| `workflow` | Move nothing, under GitHub and Jira alike, and say once: "The `In review move` binding reads `workflow`, so the repo's workflow moves the ticket to In review." |

Then start the `pr-checks` skill's monitor loop in this same session and
run it to CI's verdict. With the `Auto-merge` binding `off` or absent, a
human takes a draft PR out of draft and merges; with `Auto-merge` `on`,
`pr-checks` takes a qualifying draft PR out of draft only when arming
GitHub's auto-merge.

Done when `pr-checks` reports CI's verdict.

## After the PR

Covered elsewhere:

- CI and review run; this session watches and fixes via `pr-checks`.
- The `Auto-merge` binding governs merging. With `Auto-merge` `off` or
  absent, a human merges. With `Auto-merge` `on`, `pr-checks` checks
  whether each reviewed head qualifies and arms GitHub's auto-merge.
  Under GitHub the closing keyword closes the issue and the card moves
  to Done; under Jira the client's integration or a human moves the
  ticket.
- Release and changelog.
