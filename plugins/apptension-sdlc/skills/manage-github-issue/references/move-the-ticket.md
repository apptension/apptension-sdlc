# Move the ticket

Read when a caller moves the ticket to `In progress`, `Ready`, `In review`
or `Backlog`.

The `Board` row decides the move, under a Jira `Issue tracker` binding too.
`sdlc-tools board move` applies every rule: it reads the row, resolves the
project, its Status field and the stage's option from the live project,
adds the card when the issue has none, sets its Status, and for
`in-progress` puts the card in the iteration covering today. Pass the
stage's slug:

| Stage | Slug |
|---|---|
| `In progress` | `in-progress` |
| `In review` | `in-review` |
| `Ready` | `ready` |
| `Backlog` | `backlog` |

```bash
uv run --project "$T" sdlc-tools board move <ref> <slug>
```

`Backlog` is where a ticket waits for an answer a human must give before
anyone works it. A card moved there keeps its iteration.

Act on the output:

| Output | Do |
|---|---|
| `say` is empty | Nothing to tell the human. `moved` and `iteration` say what happened, a skip without a word included |
| `say` holds lines | Say each line once per session, and continue. A failed lookup or write never stops the run. The command keeps no state between calls, so the session does: once a line says the project could not be read, skip every later move in this session without running the command, and say nothing |
| Exit 1 or 2 | Hand the `error:` line, and any `hint:` line, to the caller, as `SKILL.md` says |

`uv run --project "$T" sdlc-tools board move --help` states the rules: which
option a stage matches, when the iteration is set or kept, and each skip.

Done when the command printed its result and each `say` line is said, or
the command's error is with the caller.
