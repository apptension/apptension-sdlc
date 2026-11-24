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
returns it, with every carriage return removed and no newline added at the
end. Both trackers can store a body differently from the text sent, so
always hash a fresh read, never the text you wrote.

GitHub:

```bash
uv run --project "$T" sdlc-tools scope hash <ref>
```

Jira: read the ticket with `jira_get_issue(issueKey: "<KEY>", detail:
"full", comments: "all")`, write its response to `<scratchpad>/<KEY>.json`
exactly as returned, then:

```bash
uv run --project "$T" sdlc-tools scope hash --from-file <scratchpad>/<KEY>.json
```

`<scratchpad>` is a throwaway directory outside the repository tree. A
response with a clipped comment exits 2: read the ticket again with
`comments: "all"`.

## Find the newest marker

The same `<ref>`, or `--from-file` on Jira:

```bash
uv run --project "$T" sdlc-tools scope marker <ref>
```

It takes the newest comment whose label line carries `**Scope refined**`,
whoever wrote it, and prints:

| Field | What it holds |
|---|---|
| `marker` | `null` with no marker. Otherwise its `comment` reference, `createdAt`, and the `date` and `hash` from its label line |
| `bodyHash`, `matches` | The current body hash, and whether the marker's hash equals it |
| `newerComments` | Every comment created after the marker, oldest first, other than Scope refined, Agent context and Plan handoff comments. Read each one when a check asks what changed |

The label line is the comment's first line, or the first line after a
leading `> [!NOTE]` attribution note and the blank lines below it. The
label matches anywhere on that line, since the Jira server puts its own
marker, such as `:claude:`, in front. Creation time orders the comments,
never the date in a label line, since two refinements can share a day.

Done when the newest marker and its hash are in hand, or there is none.

## Plan handoff freshness

A Plan handoff is stale when the newest Scope refined comment was created
after it. `scope marker` judges it in the same call: `handoff` names the
newest Plan handoff by its `comment` and `createdAt`, part 1's for a split
one, and `handoffStale` is `true` when the marker is newer, `false` when it
is not or there is no marker, and `null` with no handoff.

Hand the caller the verdict and, when stale, both comment references.
