# Pre-PR review

Read at step 9 on the design and direct tracks, after step 7 meets its
verification bar and step 8's additions (if any) are committed, and before
pushing. The micro track skips this sub-step. When the overlay declares
`evidence`, the review runs on exactly the tracks `evidence.review.tracks`
lists (`direct` and `design` by default) and skips the others. When the
overlay's `evidence` declares a gate key, the review starts when
[the gated order](evidence.md#the-gated-order) says, and with
`review.blocks: merge` it holds no push: see
[When review blocks merge](#when-review-blocks-merge).

This run decides when the review happens, what the reviewer gets, and what
happens to its findings. The **review skill** decides how the review is
done: the skill the bindings' optional `Code review skill` row names, or
`review-change` when the row is absent.

The review runs once per implementation pass. A later re-verification at
step 10 after a clean base-branch merge skips repeating it. A step 10
merge that resolves conflicts runs one pre-PR review on the resolved tree
after step 7's re-verification (and any step 8 E2E spec rerun when
conflict resolution changed behaviour or specs) and before the post-merge
push.

## 1. Build the review request

Step 7 committed the implementation and merged
`origin/<integration branch>`, and step 9 committed anything step 8 added,
so `HEAD` holds the complete tree the pull request will carry. Keep
`HEAD`'s SHA as the reviewed commit. Run
`overlay match --diff origin/<integration branch>` per
[overlay.md](overlay.md), then gather:

| Field | Value |
|---|---|
| Base | `origin/<integration branch>` |
| Ticket | Its title, body and acceptance criteria |
| Reversibility tier | The plan's tier, and its rollback plan when it has one |
| Overlay | The match output, with the text of each brief and why note it lists |
| Protected paths | One row per changed path in the output's `protected`: the path, its pattern, and the approval this session recorded for it (the human's words), or `none` |
| Why-note reopenings | Each why note the human agreed in this session to reopen, with how its `reopenWhen` condition holds |

A field with no source reads `none`, such as Overlay in a repo with no
`.ai/sdlc/overlay.yaml`.

Done when every field holds a value or `none`.

## 2. Run the review skill

Invoke the review skill by name with the request. When the
`Code review skill` row names a skill this session does not have, invoke
`review-change` instead, and add the line
`pre-PR review → review-change (<named skill> not installed)` to the pull
request's Verification field.

The result must carry an edge-case grid with every mechanism marked on
all four `check-edge-cases` axes, a verdict on each why note the request's
Overlay lists (`kept`, `reopened`, or `undone`, which is Blocking),
every finding graded **Blocking** or **Non-blocking** with `path:line`, and
a dropped-findings list: each dropped finding with its `path:line`, the
defect it claimed, the reviewer's grade and the reason, or `none`.
A `reopened` verdict on a note the request's Why-note reopenings does not
list counts as missing. A result missing any of these goes back to
the review skill once, naming what is missing. Still missing, run
`review-change` on the same request and use its result.

Then hold the Protected paths rows yourself: each row with approval
`none` is a Blocking finding, whatever the result says.

Done when a result has a complete grid, a verdict on each why note,
graded findings and a dropped-findings list or `none`, and every unapproved protected row and every `undone`
why note is among its Blocking findings.

## 3. Act on the findings

Findings come back verified. Before changing code for one, still read
the cited lines.

1. **Fix confirmed blockers in scope, and their class.** For each Blocking
   finding, check whether the same defect class appears anywhere else in
   this branch's touched code, and fix every instance together,
   test-first where the change is testable. Clear a Blocking finding on
   an unapproved protected path by restoring the path, or, under
   `dev-flow`, by the human's approval asked per
   [overlay.md](overlay.md#protected-paths).
2. **Clear each doc contradiction.** A finding marked `doc contradiction`
   names a doc line the branch adds or changes that states its broken
   behaviour as working. Fix the code, so the doc line holds, or change
   the doc line, so it states the behaviour the code has. When a
   generator writes that line, change its source and regenerate. After a
   doc-line fix, the finding goes to Left undone as Non-blocking.
3. **Commit and re-verify.** Commit the review fixes by step 9's
   convention, then re-run step 7's verification commands, the optional
   `Verification skill` when behaviour changed, and any step 8 E2E specs
   that ran when behaviour or specs changed. Step 7's verification bar
   still holds.
4. **Record each dropped Blocking finding.** It is one the reviewer graded
   Blocking and the review skill then dropped, or one you drop here because
   the cited lines show the defect is not real or not this branch's. An
   unapproved protected path and an `undone` why note are never dropped.
   Carry each one, with its `path:line`, the defect it claimed and the
   reason for the drop, into step 10's Agent context comment, per
   [pr-body.md](pr-body.md#agent-context-goes-in-a-comment), so the CI
   reviewer can test the reason. A dropped Non-blocking finding goes
   nowhere.
5. **Record Non-blocking findings.** Carry each one into step 10's
   `Left undone` field instead of widening the diff. An unrelated defect
   in untouched code may also join step 6's `Findings` list when it
   warrants a follow-up ticket.

Stop after this single review pass: fixing confirmed blockers and
re-verifying completes the review without starting another review. Only a
later step 10 merge that resolves conflicts runs a fresh review of the
resolved tree.

Done when one review pass returned a complete result, every confirmed
Blocking finding and its same-class siblings in touched code are fixed,
committed and re-verified under step 7's bar, every doc contradiction is cleared,
every dropped Blocking finding is recorded with its reason for step 10's
Agent context comment, and every Non-blocking finding is recorded for
step 10's `Left undone`.

## When review blocks merge

With `evidence.review.blocks: merge`, the review result may land after
the pull request opens, or after HEAD has moved past the reviewed commit.
Act on it by step 3, then:

1. Re-run the verification on the new HEAD per
   [Keep the checkout still](evidence.md#keep-the-checkout-still).
2. Record the review receipt per [evidence.md](evidence.md) with
   `--reviewed-head <reviewed sha>`. Pass `--fixed-through HEAD` only
   when every commit after the reviewed commit fixes this review's
   blockers; otherwise pass the reviewed commit, and the review runs again
   on HEAD. A result is always recorded with the commit it reviewed, and
   never clears another.
3. Replace the review's pending line with the receipt's `summaryLine`,
   per [Pending lines](evidence.md#pending-lines).
4. Push.

Done when the receipt is recorded, the pending line replaced and the
branch pushed.
