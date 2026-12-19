---
name: audit-agent-readiness
description: Use when judging whether agents can work in a repo safely and alone, or when setup offers it. Mines the repo's history for mistakes agents repeat, probes a disposable worktree, reads agent instructions for prose that works around a code defect, and returns improvements grouped by the highest layer where each fix works. Trigger on intent like "is this repo ready for agents", "audit agent readiness", or "why do agents keep tripping here".
---

# Audit a repo's agent readiness

Assume every contributor to this repo is an agent that sees only the files
it opened, copies the nearest example, and takes the shortest path that
works. The audit finds where that agent goes wrong here, or what the repo
makes it pay for, and names each fix at the **highest layer** where it
works. Every finding cites its **evidence**: a commit, a review thread, a
probe's output, a line of prose. A finding without evidence is a guess and
stays out of the report.

The audit changes no file in the repo. Its probes run in disposable
worktrees. Its one git write, fetching the default branch and adding those
worktrees, waits for a yes at step 1. Nothing reaches the tracker until the
human picks items.

## The layers

Highest first. A fix at a higher layer makes the mistake impossible; a fix
lower down only makes it less likely.

| Order | Layer | Key | A fix here |
|---|---|---|---|
| 1 | Codebase | `codebase` | Removes the wrong path: one owner per piece of state, one supported way per task, hidden internals, one source of truth for a list, the old pattern deleted |
| 2 | Static analysis and tests | `checks` | Fails the wrong change: a type, a lint rule or a CI check whose error names what to use instead, a test that goes red when the behaviour breaks |
| 3 | Environment | `environment` | Makes the right setup the default: one command takes a fresh worktree to green, parallel worktrees stay isolated, the toolchain is pinned |
| 4 | Prose | `prose` | An instruction an agent reads. Nothing fails when it skips one, so prose fits only a judgment call |
| 5 | Human review | `review` | A person or a review bot catches it after the change exists |

A finding's layer is the highest one where its fix works, and the finding
says why no higher layer does. A codebase finding says "highest layer".

## Two ways to run

| Run | Starts | Ends |
|---|---|---|
| Under `setup` | `setup` offers the audit, and the human accepts | Back in `setup` |
| By name | A human asks, by name or by intent | After the filing gate |

The steps are the same either way.

## 1. Read the repo's shape

Read the repo's bindings through `sdlc-tools`, which ships in
`tools/sdlc-tools/` beside this `SKILL.md`. When that directory is absent,
**stop** and say `apptension-sdlc` has to be reinstalled, because the
install is broken.

```text
T=<the directory holding this SKILL.md>/tools/sdlc-tools
uv run --project "$T" sdlc-tools bindings
```

Exit 2 means a bindings row holds a value outside its list: **stop** and
show its `error:` and `hint:` lines, so the human fixes the row.

Its `rows` give `Stack`, `Verification`, `Default branch`, `Code host`,
`CI provider` and `Issue tracker`. A repo without the section (`found:
false`), or a row reading `unknown`, gets the value from the repo itself: its manifests,
lockfiles, CI configuration, `README` and contributing docs. A value
neither source gives stays unknown, and every probe that needs it reports
`not run`.

Then list what the later steps read:

- every agent instruction file: `AGENTS.md` and `CLAUDE.md` at any depth,
  `.cursor/rules/`, `.github/copilot-instructions.md`, and any other file
  the repo's harness configuration loads;
- every repo skill: `SKILL.md` files under `.claude/skills/`,
  `.agents/skills/`, `.cursor/skills/` and any other skill directory the
  harness configuration loads. Skills the repo ships as its product are
  code, and stay off the list;
- the repo docs: `README`, contributing docs and the docs directory;
- the CI workflows, the lint, type and test configuration, and the scripts
  the manifests define.

Resolve `<remote>`, the remote that holds the default branch:
`git config branch.<default branch>.remote`. Unset, and the repo has one
remote (`git remote`): that one. Several and none configured: ask the human
which. Every later step reads the default branch as
`<remote>/<default branch>`, so a checkout on a feature branch audits what
the repo ships.

Then ask once, before any step writes to the repo's git metadata:

> The audit fetches `<remote>` and adds two temporary worktrees for its
> probes. Every checkout of this repo sees the fetched refs, so `git
> status` in yours may then report it behind, and `git worktree list`
> shows the worktrees until the audit removes them. Fetch and add them?
> (yes / no, default no)

A yes covers every `git fetch <remote>`, `git worktree add` and `git
worktree remove` this run makes. A no: step 2 reads `<remote>/<default
branch>` as last fetched and the report says so, and step 5's probes are
`not run`, declined.

Done when the stack, the verification commands, the default branch, its
remote and the tracker are known or named as unknown, the git question is
answered, and the instruction files, skills, docs and configuration are
listed.

## 2. Mine the history

Read [references/history.md](references/history.md) and follow it. It reads
the git history, review threads and, after the human's yes, past agent
session transcripts, and groups the mistakes agents repeat into **mistake
classes**.

Done when every source is read, declined or named as unavailable, and each
class has its occurrences cited.

## 3. Read the code and its checks

Read [references/checks.md](references/checks.md) and run every check in its
codebase, static analysis and human review tables, except `Suite duration`,
which step 5 settles from the probes' timing. Each mistake class from step 2
points at code: read that code first.

Done when every check in those three tables but `Suite duration` has a
result: a finding with its evidence, a pass, or `not run` with the reason.

## 4. Read the prose

Read [references/prose.md](references/prose.md) and apply every pattern to
every instruction file and repo skill step 1 listed. A hit names the code,
test or script fix that would let the text be deleted.

Done when every listed file is read against every pattern.

## 5. Probe a disposable worktree

Read [references/probes.md](references/probes.md) and run its probes in
order. Every command that may write shared state waits for the human's yes.
Then settle every check in the environment table of
[references/checks.md](references/checks.md), and its `Suite duration`
check, from the probes' results and the configuration.

Done when every probe has a result or a `not run` reason, every environment
check and `Suite duration` has a result, and every worktree and process the
probes started is gone.

## 6. Judge each finding

Merge what steps 2 to 5 found: a mistake class, a failing check, a prose hit
and a probe failure that share one cause are one finding. For each, settle:

| Field | Content |
|---|---|
| Id | `<layer key>/<slug>`, the slug naming the defect in 2 to 4 words: `environment/shared-dev-port`. The same defect gets the same id on every run, because filing deduplicates on it |
| Problem | One sentence, in the repo's own terms |
| Evidence | Each citation: commit SHA, pull request and thread, `path:line`, probe command and its output, session file and date |
| Layer | The highest layer where the fix works |
| Why not higher | Why each higher layer cannot carry the fix. "Highest layer" for codebase |
| Fix | The concrete change: the module to merge, the rule to add, the script to write, the text to delete |
| Cost | What the evidence shows the defect cost: occurrences, failed runs, review rounds, minutes lost. Ranks findings within a layer |

Leave out a finding whose fix is one of these `setup` checklist entries,
and list it on one line under **Covered by setup** instead. `setup`'s
checklist owns that gap, and a `setup` run reports or files it:

| The finding | `setup` entry |
|---|---|
| No automated review on pull requests | `automated-review-workflow` |
| No CI workflow running the verification commands on every pull request | `verification-workflow` |
| No project skill that launches and drives the application | `project-verification-skill` |

Then read the open issues [references/filing.md](references/filing.md#find-what-is-already-filed)
finds for this audit. A finding whose id is already open is listed under
**Already filed** with its issue, and leaves the numbered list.

Done when every finding has all seven fields, or sits under Covered by
setup or Already filed.

## 7. Report

Show every finding at once, grouped by layer in the table's order and
ranked by cost within each layer, numbered across all layers:

```
Agent readiness, none of it filed:

Codebase
  1. codebase/two-http-clients
     Problem: two HTTP clients, `src/api/client.ts` and `src/lib/http.ts`,
     do the same job.
     Evidence: 4 of the last 12 pull requests adding an endpoint used
     `src/lib/http.ts`, and review moved each one (#310, #322, #331, #340).
     Layer: codebase, the highest layer.
     Fix: move the 9 callers of `src/lib/http.ts` to `src/api/client.ts`
     and delete it.

Environment
  2. environment/shared-dev-port
     Problem: every checkout's dev server binds port 3000.
     Evidence: probe 3, the second checkout's `npm run dev` failed with
     EADDRINUSE.
     Layer: environment. No codebase or check fix applies: the port is
     workspace configuration, not application logic.
     Fix: derive the port from the checkout path in `scripts/dev.sh`.

Not run
  - Session transcripts: declined.

Covered by setup
  - No automated review on pull requests: `automated-review-workflow`.

Already filed
  - environment/one-command-bootstrap: #57.
```

Leave out an empty group. No findings and nothing under the other groups:
say `No agent-readiness findings.` and end the run. Under `setup`, return
to `setup`.

Done when the report is shown.

## 8. The filing gate

Read [references/filing.md](references/filing.md) and follow it. Nothing is
filed before the human picks numbers, and each issue gets its own yes.

Done when every picked finding is filed, commented on or declined, and the
human has a `Filed:` line with the URL for each one filed. Under `setup`,
return to `setup`.
