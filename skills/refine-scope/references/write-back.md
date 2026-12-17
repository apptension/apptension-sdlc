# Write approved criteria

Read when `plan-issue` holds an approved design-track plan whose
**Criteria changes** list is not empty. Each line on that list is a
written acceptance criterion the plan does not meet as written, with the
wording the human approved at the gate: changed, dropped, or added. The
operation puts that wording in the ticket body before `implement-issue`
starts, so a reviewer judges the pull request against the criteria the
gate approved.

The caller passes the ticket it read, the run shape (`dev-flow` or
standalone), and the plan's **Criteria changes** list with the **Product
decisions** lines behind it.

## 1. Draft the criteria

Write each line into the body's acceptance criteria: a changed criterion
replaces the old wording in place, a dropped one leaves the list, an added
one joins the end of it. A body with no acceptance criteria list gets an
`Acceptance criteria` section at its end for an added criterion. Keep every
other part of the body as it is.

Show the human one line per change, then ask:

> The approved plan departs from these acceptance criteria:
>
> 1. Changed: "<criterion as written>" → "<approved wording>"
> 2. Dropped: "<criterion as written>"
> 3. Added: "<approved wording>"
>
> Write the approved wording into the ticket body? (yes / no)

Done when the human has answered.

## 2. Act on the answer

| Answer | Do |
|---|---|
| Yes | Run step 3 |
| No | Keep the body. Add one line per change to the plan's **Product decisions** list, `<criterion as written> → <approved wording> (body kept)`, so the pull request's `Product decisions` row names each departure. Tell the human the automated reviewer judges the pull request against the criteria as written. Hand back to the caller, which goes on |

## 3. Write the body

1. Read the ticket again through the tracker skill's `Read the ticket`.
   When the body differs from the one the gate read, show the human what
   changed, fold it into the draft, and ask step 1's question again on the
   new draft. A no there runs step 2's No row. Never write over an edit
   the human has not seen.
2. Run `scope marker` on that read, per
   [marker.md](marker.md#find-the-newest-marker), and keep whether a
   marker matched the body before the edit.
3. Write the body through the tracker skill's `Edit the body`. Pass on to
   the human any warning it hands back, such as a degraded conversion.

The body is written whatever the card's status, unlike the Started rule
in [refine.md](refine.md#6-write-by-state): pre-flight stopped on any open
pull request, and the human's yes stands for the gate's own change.

A stop the tracker skill raises ends this operation: step 4 does not run,
and the caller acts on the stop.

Done when the body is written, or the stop is reported.

## 4. Keep the marker matching

Runs only when step 3 wrote the body and a marker matched the body before
the edit. Without a matching marker, the edited body has no marker, as
before, and the step ends.

1. Read the ticket again through `Read the ticket`.
2. Hash that body, per [marker.md](marker.md#the-body-hash).
3. Post a marker through `Post a comment`, in the format in
   [marker.md](marker.md#format). Its owner line follows
   [the design gate's form](marker.md#the-owner-line). Ask nobody who they
   are: the human has just approved the plan. List each criteria change as
   one decision line.

A standalone `plan-issue` run posts its Plan handoff after this marker, so
the handoff stays fresh.

Done when the marker is posted, or the step does not run.
