# The bar

Read by both operations, and by a caller that holds every ticket of an
iteration. This is the one list of checks a ticket must pass to be ready to
build, followed by the [set-level checks](#set-level-checks) that compare
tickets with each other.

## The single test

Someone who was not in the room can mark every acceptance criterion pass or
fail without asking anyone, apart from a
[delegated decision](#decisions-delegated-to-the-design-gate), which the
design gate answers before anyone builds. Every check below is a common way a ticket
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
| Scope agreed | The scope owner has not agreed that the ticket belongs in the current release | `Refine the scope`. The marker records the agreement |
| Release not in doubt | The body itself says nobody has settled whether the ticket gets built: "candidate for this release", "not yet signed off", "if the client approves". Or a comment newer than the newest Scope refined comment takes the ticket out: a [Left out comment](marker.md#the-left-out-comment) in force, or the recorded owner's own comment saying it is not in the release or already built. The answers to `Scope agreed` and `Not already built` settle this gap too, so ask nothing more for it | Ticket-only |
| Not already built | The product already does what the ticket asks | `Refine the scope`. The marker records the answer |
| Testable criteria | A checkbox cannot be marked pass or fail as written: a vague quality ("sensible", "relevant", "important", "fast"), or a planning note posing as a criterion ("deprioritized, keep that step manual") | Ticket-only |
| No open decision | The body leaves a product decision open: an open-questions section, "TBD", "to be confirmed", "confirmed with the client before implementation", "needs a value before build", a placeholder such as "a defined retention window" or "a configurable default" with no value, a criterion blocked on an unanswered question, or "e.g." standing in for a rule. A [delegated decision](#decisions-delegated-to-the-design-gate) is not open | Ticket-only |
| Self-contained | A criterion relies on a decision written somewhere the reader cannot see: "per the agreed revision", "as discussed", "the usual limits" | Ticket-only |
| Terms defined | A product term has two readings ("billing cycle": calendar month or contract month), or two terms may name one thing ("venue" and "partner" with no rule saying whether they differ), or a criterion rests on a term whose meaning a reader cannot settle from the ticket or what it links ("flag stale accounts", with no rule for stale). An everyday word, a term the product or its documentation already defines, or a term whose definition a criterion delivers, passes | Ticket-only |
| Criteria agree | Two criteria cannot both hold, or a criterion contradicts another part of the body ("each question is asked once" and "every ticket gets a comment with its questions", with no rule for a question two tickets share). A criterion that states an exception to another passes | Ticket-only |
| Edge cases | The body omits what the user sees on decline, cancel, removal or expiry, where the ticket adds a request someone can decline, something someone can cancel or remove, or anything that expires. Behaviour the product already has, such as cancelling a booking, stays out of this check | Ticket-only |
| Body holds the scope | A comment changes, drops or adds a criterion, or raises a product question, and the body does not reflect it. "No longer applies as written, not edited" and "Still open: file size limits" both fail. A comment whose decision the body already states passes | Ticket-only |
| Technical choices cited | A criterion names a technical choice, such as a framework, a provider or a rendering method, without the client or contract requirement behind it | `Refine the scope`. A dev-side check ignores it: the dev may have made the choice |
| One outcome | The ticket branches on a feasibility answer: "if GO, build X; if NO-GO, build Y" | Ticket-only |
| Dependencies ready | A ticket this one depends on fails a ticket-only check | Ticket-only |

## Decisions delegated to the design gate

A ticket can leave a product decision to the design gate on purpose. A
**delegated decision** is one the body names and hands over in either way:

- the body says the design gate, the design or the plan decides it, such
  as "Decide at the design gate: archive after 30 or 90 days";
- the ticket's deliverable is the owner's choice among options the body
  lists, such as "Pick the export format, CSV or XLSX, and ship it".

Options are optional in the first form and required in the second. A
delegated decision passes `No open decision`; `Confirm product decisions`
puts it on the design gate's slate, where the human decides it. Every other
open decision still fails: "TBD", "to be confirmed", an open-questions
section, a bare placeholder, or a hand-over that names no decision, such as
"the design gate settles the details". One delegated decision leaves the
ticket's other checks as they were: a "TBD" elsewhere in the body is still
a gap, and "if GO, build X; if NO-GO, build Y" still fails `One outcome`.

`Check the scope` lists each delegated decision with its verdict.
`plan-issue` sends a ticket that delegates a decision to the design track,
so the direct and micro tracks never meet one.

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
   marker fails `Body holds the scope` or takes it out, per `Release not in
   doubt`. A ticket taken out fails `Release not in doubt`. Any other failure
   is changed since refined.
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

## Set-level checks

Run by a caller that has read every ticket of an iteration. `Check the
scope` and `Refine the scope` read one ticket, so they skip these. Closed
tickets stay out, except as a dependency, which passes.

| Check | The set fails when |
|---|---|
| Shared question | Two or more tickets leave the same product question unanswered, in the same words or not. A [delegated decision](#decisions-delegated-to-the-design-gate) counts: each ticket's design gate could answer it differently |
| Term with two meanings | Two tickets use one product term with different meanings ("partner": the venue in one, the venue's company in the other), or name one thing with two terms |
| Dependency order | Tickets depend on each other in a cycle, a ticket that depends on itself included, or a ticket depends on an open ticket outside the iteration |
| Overlapping tickets | Two tickets each have a criterion that delivers the same behaviour, or their criteria set opposite rules for one behaviour. Work on the same screen with different behaviour passes. So does a ticket that depends on the other and says it extends or replaces that behaviour: the order settles which rule holds |

A dependency is what [Dependencies](#dependencies) says it is.

Each failure is one **set-level gap**: the check, every ticket it spans, and
the words from each ticket that fail it. One question or term shared by
three tickets is one gap over three tickets. Each separate cycle is one gap
that names its tickets in order, back to the first. A dependency outside
the iteration is one gap per outside ticket, naming it and every ticket
that waits on it.

> Dependency order: #12 depends on #15, #15 depends on #12.

A set-level gap changes no ticket's verdict. Done when all four checks have
passed or produced their gaps.
