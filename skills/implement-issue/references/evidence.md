# Evidence recording and checks

Read when `.ai/sdlc/overlay.yaml` declares an `evidence:` section (reported by
`overlay match` as `evidence.declared: true`). When `evidence:` is absent, skip
this reference.

`T` is `tools/sdlc-tools` beside this skill's `SKILL.md`.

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

After the pre-PR review completes on the design or direct track (and any
blocker fixes are committed and re-verified), record the reviewed commit and
post-fix commit separately:

```bash
uv run --project "$T" sdlc-tools evidence record review \
  --reviewer <review skill or reviewer> \
  --reviewed-head <reviewed sha> \
  --fixed-through HEAD \
  --open-blockers 0 \
  --track <direct|design> \
  --base origin/<integration branch>
```

Keep its `summaryLine` for step 10's **Verification** field. On the micro
track, skip recording a review receipt.

Before `git push`, check local evidence freshness:

```bash
uv run --project "$T" sdlc-tools pr evidence \
  --base origin/<integration branch> --track <micro|direct|design>
```

Resolve any `missing`, `stale` (error), `blocked` or `unknown` item before
pushing. `fixes-after-review` and a clean base-merge review warning pass.

## Step 10: recheck before opening the draft PR

After merging `origin/<integration branch>` and writing the draft PR body file,
re-verify any stale verification item and run `pr evidence` again before
`gh pr create`:

```bash
uv run --project "$T" sdlc-tools pr evidence \
  --base origin/<integration branch> --track <micro|direct|design> --body-file <path>
```
