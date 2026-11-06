# The Scope refined comment

Read when `Refine the scope` posts the comment, or when `Check the scope`
looks for one.

The **marker** is the comment that records a refinement. It says the scope
owner agreed the ticket's scope, and pins the body they agreed to by its
hash.

## Format

```
**Scope refined** · <YYYY-MM-DD> · body <hash>

Scope owner: <name or role>
- <product decision, one line each>
```

- `<hash>` is the body hash below, as written after the body was edited.
- List every product decision the refinement made, the scope agreement and
  the already-built answer included. A refinement that changed nothing
  lists the checks it confirmed.
- The comment stays fully visible, with no `<details>` block, so the scope
  owner and the dev read the same decisions.

## The body hash

The first 12 hex digits of the SHA-256 of the body, taken as the tracker
skill's `Read the ticket` returns it, with every CRLF turned into LF and no
newline added at the end.

Both trackers can store a body differently from the text sent, so always
hash a fresh read, never the text you wrote.

GitHub:

```bash
gh issue view <N> --repo <owner>/<repo> --json body --template '{{.body}}' |
  tr -d '\r' | sha256sum | cut -c1-12
```

Jira: write the description from `jira_get_issue` to
`<scratchpad>/body.md` exactly as returned, with no trailing newline, then:

```bash
tr -d '\r' < <scratchpad>/body.md | sha256sum | cut -c1-12
```

`<scratchpad>` is a throwaway directory outside the repository tree.

## Find the newest marker

1. Take every comment whose first line contains the bold
   `**Scope refined**`. Match it anywhere on that line: the Jira server
   puts its own marker, such as `:claude:`, in front.
2. The newest one counts. Order by the comment's creation time, never by
   the date in its label line, since two refinements can share a day.
3. Read its hash from the `body <hash>` part of the first line.

Done when the newest marker and its hash are in hand, or there is none.

## Plan handoff freshness

A Plan handoff is stale when the newest Scope refined comment was created
after it. Compare comment creation times, not the dates in their label
lines. For a split handoff, use part 1's creation time. With no Scope
refined comment, the handoff is current. A handoff created at the same
time as or after the newest marker is current.

Find the newest marker by the procedure above and compare its creation
time with the time returned by the tracker skill's `Find the plan handoff`.
Hand the caller the verdict and, when stale, both comment references.
