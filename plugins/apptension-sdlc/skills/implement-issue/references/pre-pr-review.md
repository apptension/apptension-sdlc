# Pre-PR review

Read at step 9 on the design and direct tracks, after step 7 meets its
verification bar and step 8's additions (if any) are committed, and before
pushing. The micro track skips this sub-step.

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
so `HEAD` holds the complete tree the pull request will carry. Run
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
Overlay lists (`kept`, `reopened`, or `undone`, which is Blocking), and
every finding graded **Blocking** or **Non-blocking** with `path:line`.
A `reopened` verdict on a note the request's Why-note reopenings does not
list counts as missing. A result missing any of these goes back to
the review skill once, naming what is missing. Still missing, run
`review-change` on the same request and use its result.

Then hold the Protected paths rows yourself: each row with approval
`none` is a Blocking finding, whatever the result says.

Done when a result has a complete grid, a verdict on each why note and
graded findings, and every unapproved protected row and every `undone`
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
4. **Record Non-blocking findings.** Carry each one into step 10's
   `Left undone` field instead of widening the diff. An unrelated defect
   in untouched code may also join step 6's `Findings` list when it
   warrants a follow-up ticket.

Stop after this single review pass: fixing confirmed blockers and
re-verifying completes the review without starting another review. Only a
later step 10 merge that resolves conflicts runs a fresh review of the
resolved tree.

Done when one review pass returned a complete result, every Blocking
finding and its same-class siblings in touched code are fixed, committed
and re-verified under step 7's bar, every doc contradiction is cleared,
and every Non-blocking finding is recorded for step 10's `Left undone`.
