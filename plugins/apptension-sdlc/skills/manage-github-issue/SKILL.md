---
name: manage-github-issue
description: GitHub issue handling, called by plan-issue, implement-issue, dev-flow, issue-authoring, refine-scope, setup, log-friction and audit-agent-readiness. Reads, edits, comments on, moves, assigns and unassigns a GitHub issue, searches open issues, ensures a provenance label, and returns the reference its pull request carries.
---

# Manage a GitHub issue

The caller has resolved the ticket to a GitHub issue and read the Dev flow
bindings. That includes a GitHub issue URL read under a Jira tracker: it
stays on this skill for every operation. `Search open issues` and `Ensure a
label` take a repository instead of a ticket.

- `<N>` is the issue number, taken from the URL when the caller passed one.
- `<owner>/<repo>` is the repository the issue lives in, or the one the
  caller names. It can be another repository than the checkout's, as
  `log-friction` filing SDLC findings elsewhere is.
- `<scratchpad>` is a throwaway directory outside the repository tree.
- `<ref>` is the issue's URL, `<owner>/<repo>#<N>` as `run-preflight`
  resolved it, or `<N>` when the issue is in the checkout's repository.

`Read the ticket`, `Find the plan handoff`, `Read the state` and `Move the
ticket` run `sdlc-tools`, which ships in `tools/sdlc-tools/` beside this `SKILL.md`.
When that directory is absent, **stop** and say `apptension-sdlc` has to
be reinstalled, because the install is broken. `T` is that directory:

```text
T=<the directory holding this SKILL.md>/tools/sdlc-tools
uv run --project "$T" sdlc-tools <group> <command> <ref>
```

`--help` on any command gives its output fields. Exit 1 means `gh`
failed: hand the `error:` line to the caller. Exit 2 is a wrong call, such
as a Jira key: hand back the `error:` and `hint:` lines.

## Operations

The caller names the operation. Read its reference and follow it. Each
reference ends on its own completion criterion.

| Operation | Called when | Read |
|---|---|---|
| Read the ticket | `run-preflight` reads a ticket at its step 4, or `refine-scope` reads one | [references/read-the-ticket.md](references/read-the-ticket.md) |
| Find the plan handoff | A caller needs the ticket's Plan handoff: `plan-issue` under `dev-flow`, a standalone `implement-issue` at step 2, or `refine-scope` settling the ticket's state | [references/find-the-plan-handoff.md](references/find-the-plan-handoff.md) |
| Read the state | A caller needs whether an issue is open, the pull requests that close it, or its board Status: `run-preflight`'s open-ticket check, `refine-scope` settling the ticket's state, `audit-agent-readiness` checking a cited bug | [references/read-the-state.md](references/read-the-state.md) |
| Post a comment | A standalone `plan-issue` posts its Plan handoff, `issue-authoring` posts an Agent context comment, `refine-scope` posts a Scope refined comment, a proposed change or a question, or `log-friction` or `audit-agent-readiness` posts a note on a duplicate issue | [references/post-a-comment.md](references/post-a-comment.md) |
| Search open issues | A caller looks for open issues before it files: by its marker's label in `setup` and `audit-agent-readiness`, by keywords for a duplicate in `log-friction` and `audit-agent-readiness` | [references/search-open-issues.md](references/search-open-issues.md) |
| Ensure a label | A caller files with a provenance label: `setup`'s `repo-setup`, `log-friction`'s `friction-log`, `audit-agent-readiness`'s `agent-readiness` | [references/ensure-a-label.md](references/ensure-a-label.md) |
| Edit the body | `refine-scope` writes the scope owner's approved body | [references/edit-the-body.md](references/edit-the-body.md) |
| Move the ticket | A caller moves the ticket to `In progress`, `Ready`, `In review` or `Backlog` | [references/move-the-ticket.md](references/move-the-ticket.md) |
| Assign to me | A caller starts work on the ticket (step 4) | [references/assign-to-me.md](references/assign-to-me.md) |
| Unassign me | `refine-scope` sends a product question back under `dev-flow`, after step 4 assigned the dev | [references/unassign-me.md](references/unassign-me.md) |
| Ticket reference for a pull request | `implement-issue` writes the PR body at step 10 | [references/ticket-reference.md](references/ticket-reference.md) |

## Order between operations

- Run `Read the ticket` before `Find the plan handoff`: the handoff comes
  from the comments that read fetched.
- A Plan handoff: `Post a comment` with every part, then `Move the ticket`
  to `Ready`.
