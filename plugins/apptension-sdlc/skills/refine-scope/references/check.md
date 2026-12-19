# Check the scope

Read when a skill or a human needs a read-only verdict on whether a ticket
is ready to build. Write nothing: no comment, no edit, no move.

## 1. Read the ticket

A calling skill passes the ticket it has already read through the tracker
skill's `Read the ticket`: use that. Run by name, resolve the tracker with
`uv run --project "$T" sdlc-tools tracker resolve <ticket reference>`,
acting on its output as `run-preflight`'s `Resolve the tracker` says. Then
read the ticket with the same operation. A stop there ends the run.

Settle the ticket's state using the State table and tracker-read rules in
[Refine the scope, step 1](refine.md#1-read-the-ticket).

Done when the body, every comment and the state are in hand.

## 2. Find the marker

Run `scope marker` on the ticket, per
[marker.md](marker.md#find-the-newest-marker). It finds the newest
`**Scope refined**` comment and its hash, hashes the body, and lists the
comments newer than the marker.

## 3. Decide the verdict

Read the optional `Scope refinement` row of the bindings
`uv run --project "$T" sdlc-tools bindings` prints. `required` requires a
marker for Open and Planned tickets; an absent row means a marker is
optional. Take the first
row that holds.

| Ticket | Verdict |
|---|---|
| A marker, and a comment newer than the marker takes the ticket out, per `Release not in doubt` in [the-bar.md](the-bar.md) | **Not ready**, with that comment as the gap |
| A marker, and a comment newer than the marker raises a product question the body does not reflect, such as someone other than the recorded owner saying the ticket does not belong in the release | **Not ready**, with the question as the gap. A sent-back question stays a gap until the body records its answer, however the human reads the other changes |
| A marker, and its hash differs from the body or a comment newer than the marker fails `Body holds the scope` | **Changed** |
| A marker whose hash matches the body | Run `Dependencies ready` from [the-bar.md](the-bar.md). It passes: **Ready**. It fails: **Not ready**, with the dependency's gap |
| No marker | Run every ticket-only check in [the-bar.md](the-bar.md). When `Scope refinement` is `required` and the state is Open or Planned, add the gap: `Scope refinement: required, but no Scope refined comment records the scope owner's agreement`. No gaps: **Ready**. Otherwise: **Not ready**, with each gap |

A Started ticket without a marker gets every ticket-only check and no
required-marker gap. Refinement gives it no marker, so requiring one would
block it for good.

A matching marker stands for every check about this ticket's own body: the
refinement ran them with the scope owner, so they do not run again. The
hash pins this body only, and a dependency can change after the
refinement, so `Dependencies ready` runs before every Ready verdict.

With every verdict, list each
[delegated decision](the-bar.md#decisions-delegated-to-the-design-gate)
the body holds, with the body's words and any options it lists.

Done when the verdict, any gaps and any delegated decisions are in hand.

## 4. Hand back the verdict

| Verdict | Hand back | The caller |
|---|---|---|
| Ready | `Scope: Ready`, with the marker's date when there is one, then one `Delegated to the design gate: <decision>` line per delegated decision | Continues, and keeps the delegated lines for the design gate |
| Not ready | `Scope: Not ready`, then each gap on its own line, per [the-bar.md](the-bar.md#a-gap), then one `Delegated to the design gate: <decision>` line per delegated decision the body holds | Stops, lists each gap, and names `refine-scope`: the scope owner runs `Refine the scope` on the ticket |
| Changed | `Scope: Changed since refined on <marker date>`, then what changed: "the body", or each newer comment by author and date, then one `Delegated to the design gate: <decision>` line per delegated decision the body holds | Asks the human the question below. Yes is Not ready, with the change as its one gap. No runs `Dependencies ready`: it passes, Ready, and keeps the delegated lines for the design gate; it fails, Not ready with the dependency's gap. A caller that only reports verdicts, such as `refine-iteration`, reports Changed with what changed and leaves the question unasked |

> The ticket changed after its scope was refined on <date>: <what changed>.
> Did that change the scope? (yes / no)

Run by name, print the verdict, its gaps and its delegated lines, and ask the Changed question
yourself.

Done when the caller, or the human who ran it, has the verdict.
