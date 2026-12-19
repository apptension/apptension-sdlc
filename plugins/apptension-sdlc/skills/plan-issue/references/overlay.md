# Client overlay

Read at step 5, once you know which paths the change touches, on every
track. A repo customizes the flow through its client overlay,
`.ai/sdlc/overlay.yaml`, and its why notes, `.ai/sdlc/why/<id>.md`. Both
are optional.

`T` is `tools/sdlc-tools` beside this skill's `SKILL.md`. When that
directory is absent, **stop** and say `apptension-sdlc` has to be
reinstalled, because the install is broken. Pass every path the plan
creates, edits or deletes:

```text
uv run --project "$T" sdlc-tools overlay match <path>...
```

| Output | Do |
|---|---|
| `errors` holds entries | **Stop.** Say each entry as `path:line: message`, and say `sdlc-tools inspect` lists every problem in the overlay |
| `briefs` | Read each `brief` file. It binds the plan like the conventions do |
| `why` | Read each note's `file`. A **why note** records a deliberate decision on the paths it names. The plan keeps that decision. A plan that undoes it names the note, states why its `reopenWhen` condition holds now, and puts reopening it on the design track's product-decisions slate. On the micro and direct tracks, undoing a why-noted decision fails the track: take the design track |
| `protected` | A **protected path** changes only with the human's approval. Name each matched path in the plan, or in the call on the micro track, and ask the human to approve editing it. A path they do not approve leaves the plan |
| `generated` | A **generated file** comes from its source. The plan changes that source and names the regeneration: the entry's `regenerate` command, or the repo's generator as its instructions file (`CLAUDE.md` or `AGENTS.md`) describes when the entry has none. It names no hand-edit to a matched path |
| All lists empty | Nothing binds these paths |

Run it again when the plan's paths change before approval.

Done when every brief and why note listed is read, and every protected path
is approved or out of the plan.
