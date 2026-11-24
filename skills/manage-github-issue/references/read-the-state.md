# Read the state

Read when a caller needs whether an issue is open, the pull requests that
close it, or its card's Status on the board: `run-preflight`'s open-ticket
check, `refine-scope` settling the ticket's state, or
`audit-agent-readiness` checking a bug that agent instructions cite. For the
body, comments and images, run [Read the ticket](read-the-ticket.md).

```bash
uv run --project "$T" sdlc-tools ticket state <ref>
```

Hand back what it prints: `state` (`OPEN` or `CLOSED`), `stateReason`
(`COMPLETED` or `NOT_PLANNED` on a closed issue), `closedAt`, the
`pullRequests` that close the issue with their states, `openPullRequests`,
and `board`, the card's Status on the project the bindings' `Board` row
names. The command reads every page of both lists. An issue in a repository
this account cannot read exits 1: hand back the error.

Done when the caller has the state, or the error.
