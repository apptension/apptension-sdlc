# Evidence recording and checks

Read when `.ai/sdlc/overlay.yaml` declares an `evidence:` section (reported by
`overlay match` as `evidence.declared: true`). When `evidence:` is absent, skip
this reference.

`T` is `tools/sdlc-tools` beside this skill's `SKILL.md`.

`overlay match`'s `evidence` object declares a **gate key** when a
`verification.phases[]` entry or `review` has `blocks: merge` or an `after`.
`review.tracks` picks the tracks the review runs on in either order. With a gate key, steps 7, 9 and 10 run in
[the gated order](#the-gated-order). Without one, they run as written:
verify, review, push, open the pull request.

## Step 7: record verification

Run each configured verification command (or each declared phase with
`--phase <name>`) through `sdlc-tools evidence record verification` on a clean
committed tree:

```bash
uv run --project "$T" sdlc-tools evidence record verification \
  --base origin/<integration branch> [--phase <name>] -- <command...>
```

Keep each command's printed `summaryLine` for step 10's **Verification** field.
Every non-zero run stays `blocked`; `pr evidence` does not auto-clear an
environment-caused red, so rerun until the configured command exits 0 or
escalate to the human.

## Step 9: record pre-PR review and check before pushing

After the pre-PR review completes on a track it covers (and any blocker
fixes are committed and re-verified), record the reviewed commit and
post-fix commit separately:

```bash
uv run --project "$T" sdlc-tools evidence record review \
  --reviewer <review skill or reviewer> \
  --reviewed-head <reviewed sha> \
  --fixed-through HEAD \
  --open-blockers 0 \
  --track <micro|direct|design> \
  --base origin/<integration branch>
```

`--fixed-through HEAD` claims that every commit after the reviewed commit
fixes this review's blockers. With no blocker fix committed, pass the
reviewed commit as `--fixed-through`, so a commit the review never saw
cannot pass as reviewed.

Keep its `summaryLine` for step 10's **Verification** field. On a track
outside `evidence.review.tracks` (micro, by default), skip recording a review
receipt.

Before `git push`, check local evidence freshness:

```bash
uv run --project "$T" sdlc-tools pr evidence \
  --base origin/<integration branch> --track <micro|direct|design> --gate publish
```

Resolve any `missing`, `stale` (error), `blocked` or `unknown` item before
pushing. `fixes-after-review`, a clean base-merge review warning and an item
with `gate: merge` pass.

## Step 10: recheck before opening the PR

After merging `origin/<integration branch>` and writing the PR body file,
re-verify any stale verification item and run `pr evidence` again before
`gh pr create`:

```bash
uv run --project "$T" sdlc-tools pr evidence \
  --base origin/<integration branch> --track <micro|direct|design> \
  --gate publish --body-file <path>
```

## The gated order

A **publish step** is a phase, or the review, with `blocks: publish` (the
default); it holds the push and `gh pr create`. A **merge step** has
`blocks: merge`; it holds only `pr-checks` arming auto-merge or handing the
pull request off, and `pr-checks` checks that with `pr evidence --gate merge`.

1. **Publish phases, at step 7.** Run them in declared order, each once its
   `after` phase has passed.
2. **Merge steps start** once their `after` phase passes; one with no
   `after` starts once every publish phase has passed. The review is a step
   too: with `blocks: merge` it follows this rule; with `blocks: publish` and
   an `after`, it starts once that phase passes and holds the push. Start
   each merge step in the background when the harness can run background
   work (a background job or a subagent). Otherwise start it right after
   `gh pr create` at step 10, before `pr-checks` starts. A publish-blocking
   review never waits for the pull request: without background work, it
   runs in order, after the publish phases and before the push.
3. **Push and open** once `pr evidence --gate publish` passes. A running or
   pending merge step holds neither. `policy.prStateOnOpen` still decides
   draft or ready.
4. **Before `pr-checks` starts**, every merge step is running or finished.

### Keep the checkout still

`evidence record verification` marks a run `blocked` when HEAD, the tree or
the base moved during it, or the tree was dirty before or after; untracked
files count. While a phase runs, change nothing in the checkout: write the
PR body file outside it (such as under `mktemp -d`). The review reads only,
so it runs alongside. Work that changes the tree (step 8's specs, a fix, a
step 10 merge) waits for the running phases to finish.

A commit after a step started makes its result stale. Rerun the publish
phases on the new head and restart the merge phases there. The review stays
on the commit it reviewed, per [pre-pr-review.md](pre-pr-review.md).

### Pending lines

Step 10's **Verification** field holds one line per merge step not finished
on HEAD, in exactly one of these forms, the phase inside the backticks as
`summaryLine` writes it, so two phases that share a command stay apart, with `<sha12>` the first 12
characters of the commit the step runs on (the reviewed commit for the
review):

```text
`<command> (<phase>)` → pending on <sha12>
pre-PR review (<reviewer>) → pending on <sha12>
```

When a step lands, replace its line with its `summaryLine` in the body file,
and once the pull request is open, run `gh pr edit <pr> --body-file <path>`.

### A merge step lands

| Result | Do |
|---|---|
| Phase passed | Replace its pending line |
| Phase failed | Debug it as step 7 does, commit the fix, rerun per [Keep the checkout still](#keep-the-checkout-still), push, and update the lines |
| Review returned | Act on it per [pre-pr-review.md](pre-pr-review.md#when-review-blocks-merge) |
