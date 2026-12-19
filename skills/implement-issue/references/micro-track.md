# Micro track

Read at step 6 when the plan's track is micro.

The **named surface** is the file or component the plan recorded, at
that granularity, plus its companion edits. A **companion edit** is one the
repo's instructions file (`CLAUDE.md` or `AGENTS.md`) requires alongside
every change of that kind, such as a version bump and the files a generator rewrites from it. Every step runs as
on any track, except promotion, step 7, and step 9 below.

## Promotion

Touching anything outside the named surface is a promotion (`plan-issue`'s
`The design gate`). A companion edit is inside. Any other line in any other
file is outside. Keep the branch and the diff; revert nothing.

| Run | Do |
|---|---|
| Under `dev-flow` | Return to `plan-issue`'s gate with the change as it stands. Once the gate approves it, resume here at step 6 on the same branch without repeating step 3 |
| Standalone | Stop, per [the promotion stop](standalone.md#the-promotion-stop) |

After promotion, every later step runs as for the track the gate chose.

## Step 7 on the micro track

Run only the commands the touched paths bind. Read that off the bindings'
`Verification` row only: skip a command only when the row makes it
conditional on paths the change does not touch. A row with no conditions
runs whole. Never infer the paths a command covers from its name.

## Step 9 on the micro track

Skip step 9's pre-PR review sub-step, unless the overlay declares
`evidence` and `evidence.review.tracks` lists `micro`.
