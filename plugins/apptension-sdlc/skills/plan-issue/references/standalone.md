# A standalone run

Read when the run is standalone: no `dev-flow` invoked this skill.

## What a standalone run leaves out

- Skip step 4. Assign nobody and move nothing to In progress. The
  implementation run assigns whoever runs it.
- Cut no branch.
- Product decisions the human sends back at the gate post their comment
  and move the card to `Backlog`, and the run ends with no handoff. The
  run assigned nobody, so nobody is unassigned.
- Any written spec and plan stay behind as untracked working files under
  untracked `Specs and plans` paths (or `docs/specs/` and `docs/plans/`
  when that row is absent or `unknown`, or any path already ignored by
  `.gitignore`), so `run-preflight`'s clean-tree check lets the later
  `implement-issue` run start on this tree. When `Specs and plans` marks
  its paths as tracked, write no files during standalone planning and
  carry the approved plan in the Plan handoff comment only.

## Post the plan handoff

The comment carries the plan to a fresh `implement-issue` session; the
human approves by starting that run. Post one comment once the human
agrees to the plan.

```
**Plan handoff** · <track> · <YYYY-MM-DD>

<plan summary, at most 2 sentences>

<track body>
```

| Track | Track body |
|---|---|
| Design | The approved plan, plus any written spec, verbatim. The plan states the reversibility tier and holds a `One-way door` ticket's rollback plan |
| Direct | The confirmed one-line reason the change met the four criteria, with its reversibility tier |
| Micro | The named surface, with its reversibility tier |

Invoke the tracker skill (`manage-github-issue` or `manage-jira-ticket`,
per the tracker `run-preflight` resolved) to `Post a comment` with that
body, saying it is a plan handoff and naming its track. The tracker skill
decides how the track body renders. A stop it raises ends the run before
the Ready move.

A new `plan-issue` run posts a new comment. The newest one counts.

## Move to Ready

Invoke the tracker skill to `Move the ticket` to `Ready`. It owns every
skip, announcement and stop for that stage. On GitHub, use
`sdlc-tools board move <ref> ready`, not `gh project item-edit`.

## Hand over

Stop. Tell the human the ticket is ready for `implement-issue` and how to
start that skill by name:

| Harness | How to start it |
|---|---|
| Claude Code | `/apptension-sdlc:implement-issue <ticket>` |
| Any other | Ask for the `implement-issue` skill by name |
