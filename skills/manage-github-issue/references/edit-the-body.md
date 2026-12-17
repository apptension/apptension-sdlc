# Edit the body

Replace the ticket's body with the one the scope owner approved.

Write the whole body to a file in `<scratchpad>`. A body built from
`ticket read` leaves out its `boundary` markers: they are not part of the
body. Then:

```bash
gh issue edit <N> --repo <owner>/<repo> --body-file <path>
```

The command replaces the body. GitHub keeps the earlier body in the
issue's edit history. A non-zero exit means the body was not written:
report the command's output to the caller.

Done when the command exited 0.
