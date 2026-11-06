# Read the state

Read when a caller needs only whether an issue is open or closed:
`audit-agent-readiness` checking a bug that agent instructions cite. For the
body, comments and images, run [Read the ticket](read-the-ticket.md).

```bash
gh issue view <N> --repo <owner>/<repo> --json state,stateReason,closedAt
```

Hand back `state` (`OPEN` or `CLOSED`), `stateReason` (`COMPLETED` or
`NOT_PLANNED` on a closed issue) and `closedAt`. A command that exits
non-zero, such as an issue in a repo this account cannot read: hand back the
error.

Done when the caller has the state, or the error.
