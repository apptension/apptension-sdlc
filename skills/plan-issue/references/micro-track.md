# The micro track

Read when the design gate at step 5 picks the micro track.

## The call

State the call and the ticket's reversibility tier in one line and keep
going. Do not wait for confirmation:
the human naming the surface is the sanction for skipping the design track,
and it lapses when the change leaves that surface.

> `index.module.css` only, no exported behaviour, no new dependency, tier
> `Composes` — micro track, implementing now.

Done when the call is stated.

## What the micro track waives and keeps

| Step | On the micro track |
|---|---|
| Spec and plan, `The design gate` | Waived, as on the direct track |
| Human confirmation, `The design gate` | Waived: state the call, do not wait |
| Verification, `implement-issue`'s `Verify` | Only the commands the touched paths bind; `implement-issue`'s micro-track reference states the waiver |
| E2E tests, `implement-issue`'s `E2E tests` | Skipped, whatever the `E2E` row says |
| `Pre-flight` | Kept, every check |
| Craft checklist, `implement-issue`'s `Implement` | Kept |
| TDD, `implement-issue`'s `Implement` | Kept, under that step's definition of testable |
| `pr-checks` monitor loop | Kept, unchanged |
| PR body, board sync, commit convention | Kept |

## Promotion

The micro track ends the moment implementation touches anything outside the
named surface. A companion edit (step 5) is inside it. Any other line in any
other file is outside. The named surface never widens to take one more line
elsewhere.

- Keep the branch and the diff. Revert nothing.
- Treat none of the diff as sanctioned; judge it with the whole change.
- Return to step 5 of this skill and run the gate against what the change
  turned out to be, its reversibility tier first: the direct track if its
  four criteria hold and the tier is not `One-way door`, the design track
  otherwise. `implement-issue` notices the promotion and says what
  happens next. Under `dev-flow` it returns here, and once the gate
  approves the change, the run resumes at `implement-issue`'s `Implement`
  on the same branch. A standalone run stops.
- Re-run everything the micro track waived: the human confirmation, and the
  full binding verification suite against the whole diff.

Promotion is one-way: never demote to the micro track mid-flight, however
small the remaining work looks. Gate on whether the change can break
something you did not read, never on diff size.
