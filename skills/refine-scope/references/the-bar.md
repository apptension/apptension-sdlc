# The bar

Read by both operations. This is the one list of checks a ticket must pass
to be ready to build.

## The single test

Someone who was not in the room can mark every acceptance criterion pass or
fail without asking anyone. Every check below is a common way a ticket
fails that test.

## What the checks read

- The ticket body: context, the work, the acceptance criteria, any notes.
- Every comment, except the execution detail around the ticket: a
  `**Scope refined**` comment, an `**Agent context**` comment and a
  `**Plan handoff**` comment. Match each bold label anywhere on the
  comment's label line: its first line, or the first line after a leading
  `> [!NOTE]` attribution note.
- For `Dependencies ready`, each ticket this one depends on.

An illustration in the context, such as "tiers (e.g. front row vs back
row)", explains the ask and passes. The same words inside a criterion, where
they stand in for the rule, fail.

## The checks

`Check the scope` runs the rows marked **ticket-only**: a reader decides
them from the ticket and its dependencies alone. `Refine the scope` runs
every row, because the other three need the scope owner.

| Check | A ticket fails when | Runs in |
|---|---|---|
| Scope agreed | The scope owner has not agreed that the ticket belongs in the current release. A body calling the ticket a "candidate" or "not yet signed off" is the usual sign | `Refine the scope`. The marker records the agreement |
| Not already built | The product already does what the ticket asks | `Refine the scope`. The marker records the answer |
| Testable criteria | A checkbox cannot be marked pass or fail as written: a vague quality ("sensible", "relevant", "important", "fast"), or a planning note posing as a criterion ("deprioritized, keep that step manual") | Ticket-only |
| No open decision | The body leaves a product decision open: an open-questions section, "TBD", "to be confirmed", "confirmed with the client before implementation", "needs a value before build", a placeholder such as "a defined retention window" or "a configurable default" with no value, a criterion blocked on an unanswered question, or "e.g." standing in for a rule | Ticket-only |
| Self-contained | A criterion relies on a decision written somewhere the reader cannot see: "per the agreed revision", "as discussed", "the usual limits" | Ticket-only |
| Terms defined | A product term has two readings ("billing cycle": calendar month or contract month), or two terms may name one thing ("venue" and "partner" with no rule saying whether they differ) | Ticket-only |
| Edge cases | The body omits what the user sees on decline, cancel, removal or expiry, where the ticket adds a request someone can decline, something someone can cancel or remove, or anything that expires. Behaviour the product already has, such as cancelling a booking, stays out of this check | Ticket-only |
| Body holds the scope | A comment changes, drops or adds a criterion, or raises a product question, and the body does not reflect it. "No longer applies as written, not edited" and "Still open: file size limits" both fail. A comment whose decision the body already states passes | Ticket-only |
| Technical choices cited | A criterion names a technical choice, such as a framework, a provider or a rendering method, without the client or contract requirement behind it | `Refine the scope`. A dev-side check ignores it: the dev may have made the choice |
| One outcome | The ticket branches on a feasibility answer: "if GO, build X; if NO-GO, build Y" | Ticket-only |
| Dependencies ready | A ticket this one depends on fails a ticket-only check | Ticket-only |

## Dependencies

A dependency is a ticket the body or a comment names under "depends on",
"blocked by" or "requires". A ticket this one feeds, supersedes or relates
to is not one.

1. Resolve each dependency through the tracker skill's `Read the ticket`.
   A dependency named by another key, such as a client reference `UN-9`,
   is resolved by searching the tracker for that key in titles. One you
   cannot resolve is a gap: name the reference.
2. A closed dependency passes.
3. An open dependency with a marker, per [marker.md](marker.md): it passes
   when the marker's hash matches its body and no comment newer than the
   marker fails `Body holds the scope`. Otherwise it fails as changed since
   refined.
4. Run the ticket-only checks on every other open dependency, except
   `Dependencies ready`: a dependency's own dependencies are not read.

A failing dependency is one gap on this ticket: name the dependency and its
first failing check.

## A gap

Each failure is one **gap**: the check it fails, and the words or the
missing piece that fail it, quoted or named in one line.

> No open decision: "Notifications older than a defined retention window are
> archived" names no window.

A failure that fits two checks is one gap, under the check that fits best.
Done when every check the operation runs has passed or produced its gaps.
