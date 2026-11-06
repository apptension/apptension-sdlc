# Edit the body

Read when `refine-scope` writes the body the scope owner approved.

Write the whole body to a file in `<scratchpad>`, then:

```bash
gh issue edit <N> --repo <owner>/<repo> --body-file <path>
```

The command replaces the body. GitHub keeps the earlier body in the
issue's edit history. A non-zero exit means the body was not written:
report the command's output to the caller.

Done when the command exited 0.
