# Client overlay

Read at step 6 before the first edit, again when the change reaches a path
the plan did not name, and at step 9's pre-PR review, which hands the
output to the review skill. A repo customizes
the flow through its client overlay, `.ai/sdlc/overlay.yaml`, and its why
notes, `.ai/sdlc/why/<id>.md`. Both are optional.

`T` is `tools/sdlc-tools` beside this skill's `SKILL.md`. When that
directory is absent, **stop** and say `apptension-sdlc` has to be
reinstalled, because the install is broken. At step 6, pass every path the
change creates, edits or deletes. At step 9, take the paths from the
branch:

```text
uv run --project "$T" sdlc-tools overlay match <path>...
uv run --project "$T" sdlc-tools overlay match --diff origin/<integration branch>
```

## Act on the output

| Field | Do |
|---|---|
| `errors` | **Stop** on any entry. Say each as `path:line: message`, and say `sdlc-tools inspect` lists every problem in the overlay |
| `briefs` | Read each `brief` file before editing the paths in its `matched`. It binds the change like the conventions do |
| `why` | Read each note's `file`. See [Why notes](#why-notes) |
| `protected` | See [Protected paths](#protected-paths) |
| `generated` | A matched path is a **generated file**. Edit its source and run the entry's `regenerate` command, which rewrites the file. With no `regenerate`, run the repo's generator as its instructions file (`CLAUDE.md` or `AGENTS.md`) describes |
| `prSections` | Keep the list for step 10's Overlay sections field |

## Why notes

A **why note** records a deliberate decision on the paths it names, often
one that looks like a mistake: a workaround, a guard, an odd format. Keep
the decision. An edit to a matched path that undoes it needs both:

- the note's `reopenWhen` condition holds now, and you can say how;
- the human agrees, in this session, after you name the note and that
  condition.

Without both, change the approach so the decision stands. With both, the
pull request updates the note: `status: superseded` and a `superseded-by`
note, or a new `reopen-when`.

## Protected paths

A **protected path** changes only with the human's approval. The design
gate's approved plan approves the protected paths it names. Before editing
any other matched path, ask:

> `<path>` is protected by the repo's overlay (`<pattern>`). Edit it for
> this ticket? (yes / no)

Record each approval in the session: the path and the human's words. A
`no` leaves the path as it is: find another approach, or stop and ask.

Done when every brief and why note listed is read, every protected path
you edit has an approval on record, and step 10 has the `prSections` list.
