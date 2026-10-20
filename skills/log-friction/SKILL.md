---
name: log-friction
description: Manual skill, run when the human names it or dev-flow invokes it once its pull request settles. Reviews a finished run for friction, names the fix that would have prevented each finding, and drafts an issue per finding the human picks.
---

# Log a run's friction

Look back over a run that reached its draft pull request and find its
**friction**: every place the agent lost time or went wrong for a reason a
better-equipped project or SDLC would have removed. Each finding names its
**fix**, the change that would have let the agent resolve it alone,
reliably and within the project's intent. A finding reaches a tracker only
when the human picks it.

## Two ways to run

| Run | Starts |
|---|---|
| Under `dev-flow` | When `dev-flow` invokes it, at its step 3 |
| By name | When a human asks, on the run in this session: for example a session about to end before its pull request settles |

`<N>` is the pull request this session opened. Run by name with none in the
session, ask which pull request before step 1.

## 1. Gather the evidence

Read all three sources before judging any of them.

| Source | Read |
|---|---|
| Run history | This session's own context, start to now: every command, failure, retry, search and question. A compacted session: say once that its early steps may be missing, then judge what remains |
| Review threads | Every thread `pr-checks`' `Review-comment query` returns, from every reviewer, resolved threads included |
| CI | The checks, the branch's newest 1,000 failed runs, and the commits pushed after the pull request opened |

```bash
gh pr checks <N>
gh run list --branch <branch> --status failure --limit 1000 --json databaseId,workflowName,createdAt
gh run view <run-id> --log-failed
gh pr view <N> --json createdAt,commits
```

Done when every source is read, or its read failed and you named the
failure.

## 2. Find the friction

| Type | Signal |
|---|---|
| Undocumented knowledge | A flag, env var or command found by trial: a rerun with an extra option, a failure cleared by a setting no binding names |
| Long path | A discovery that took several steps where one should do: repeated searches for one thing, many files read to find one value, a missing tool |
| Architecture deviation | Code that skipped the project's own primitives or patterns, most often caught by a review thread or a fix commit |
| SDLC gap | A skill step, binding or check that was missing, unclear or misleading: a step the agent guessed at, a binding that did not match the repo, a check that failed for the wrong reason |

Friction is the overhead around the work. The ticket's own work, and a
review that changed a genuine design choice through the normal loop, are
the run doing its job.

Write each finding as:

- **Type**, from the table.
- **What happened**, one line, citing the evidence: the command, the thread,
  the run.
- **Fix**: a concrete change, such as a bindings row, a `CLAUDE.md` or
  `AGENTS.md` line, a skill step, a script or a lint rule.
- **Class**, by where the fix lives:

  | Class | The fix lives in |
  |---|---|
  | Project | This repo: `CLAUDE.md` or `AGENTS.md`, its bindings, docs, project skills or tooling |
  | SDLC | An `apptension-sdlc` skill, reference or check |

  A fix that fits both is SDLC when every repo would hit the friction, and
  project when only this one would.

Done when every retry, detour and review round in the evidence is either a
finding with its fix and class, or judged the run doing its job.

## 3. Report

No findings: say `No friction in this run.` and end the run.

Otherwise show every finding at once, project first, numbered across both
classes:

```
Friction in this run, none of it filed:

Project
  1. Undocumented knowledge: `npm test` passed only with `UV_FROZEN=1`,
     found after two failed runs.
     Fix: name the variable in the `Verification` binding.

SDLC
  2. SDLC gap: the workspace step never installs dependencies in a new
     worktree, so the first verification failed.
     Fix: add the install to the workspace step.
```

## 4. The filing gate

Ask one question per class that has findings, project first.

Project, with `<tracker>` named from the `Issue tracker` binding:
`GitHub Issues`, or `Jira` with the row's recorded keys:

> File any of the project findings on <tracker>? (numbers, enter for none)

SDLC: read [references/sdlc-filing.md](references/sdlc-filing.md) first. It
resolves the destination, words the question, and governs the draft and a
refused filing.

For each picked number, in order, except a printed SDLC draft, which
`references/sdlc-filing.md` governs whole:

1. Search the destination for an open issue on the same friction. GitHub:
   `gh issue list --repo <owner>/<repo> --state open --search "<keywords>"`.
   A project finding under a Jira tracker: `jira_search` with
   `project in (<every recorded key>) AND statusCategory != Done AND
   text ~ "<keywords>"`. A match: show it and offer a comment on it in
   place of a new issue. The comment takes a yes of its own, and goes to
   the destination by name: GitHub,
   `gh issue comment <N> --repo <owner>/<repo> --body-file <path>`; Jira,
   `manage-jira-ticket`'s `Post a comment`. A search that fails leaves
   duplicates unknown: say so with the error, and draft only on the
   human's word for that finding.
2. Draft the issue in full per `issue-authoring` and put it before the
   human. Filing runs on that issue's yes, per `issue-authoring`.

An empty answer files nothing.

Done when every picked finding is filed, commented on, printed or declined,
and the human has a `Filed:` line with the URL for each one filed.
