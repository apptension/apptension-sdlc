---
name: review-change
description: Code review of a branch's full diff, before its pull request opens or, when the evidence overlay makes review block merge, alongside the merge-blocking steps, called by implement-issue's pre-PR review. Runs one review pass through the highest available reviewer tier, marks every changed mechanism on the check-edge-cases axes, verifies each finding against the tree, and returns them graded Blocking or Non-blocking.
---

# Review a change

Review one branch's diff against its base and return verified, graded
findings. The caller decides when a review runs and what happens to its
findings; this skill decides how the review is done. It reads and reports.
It never edits a file, commits or pushes.

## 1. Take the request

The caller hands over a **review request**:

| Field | Holds |
|---|---|
| Base | The ref the branch merges into, such as `origin/main`. The diff is `git diff <base>...HEAD` |
| Ticket | Title, body and acceptance criteria |
| Reversibility tier | The plan's tier, and its rollback plan when it has one |
| Overlay | The `overlay match --diff <base>` output: each domain brief and why note with its text |
| Protected paths | One row per changed path a `protected` entry matches: the path, its pattern, and the approval the session recorded (the human's words) or `none` |
| Why-note reopenings | Each why note the human agreed to reopen in this session, with the `reopenWhen` condition the caller showed holds |

A field the repo has no source for reads `none`, such as Overlay in a repo
without `.ai/sdlc/overlay.yaml`. A request missing a field outright goes
back to the caller, naming the field. Then read these yourself:

- `REVIEW.md` at the repository root, when present. Its focus areas,
  exclusions and severity thresholds apply on top of
  [the procedure](references/procedure.md).
- The repository's convention file (`CLAUDE.md`, `AGENTS.md` or
  `GEMINI.md`), for generated paths and repository rules.

Done when every field holds a value or `none`, and you know whether
`REVIEW.md` exists.

## 2. Run the review

Pick the first tier this session supports. When a tier fails to run or
returns unusable output, fall through to the next, so the review still
happens.

| Tier | Reviewer | Rules |
|---|---|---|
| 1 | A read-only worker on a different model or provider | Prefer a shared workspace over a fresh clone or worktree, so it reads this checkout without reinstalling dependencies. Tell it to edit no files, run no mutating commands, and return findings only. After it returns, check `git status` is clean, and discard any edit it made before going on |
| 2 | A fresh read-only subagent in this session | Same instructions as tier 1 |
| 3 | You, inline | Follow the procedure yourself |

At tiers 1 and 2, hand the reviewer the request, `REVIEW.md` when present,
the text of [references/procedure.md](references/procedure.md), and the
text of the `check-edge-cases` skill's `SKILL.md`, since a reviewer on
another model or provider may not have either skill.

Done when a reviewer returned the procedure's output: an edge-case grid,
a verdict on each why note, and a list of findings.

## 3. Complete the grid

Read the edge-case grid. A mechanism with a blank axis goes back to the
reviewer once, with the mechanism and the axis named. At tier 3, mark it
yourself. Any axis still blank after that, mark it yourself before going
on.

Done when every mechanism has a mark on all four axes.

## 4. Verify and grade every finding

When this session has a skill for handling code review feedback, or
`REVIEW.md` defines grading rules, grade by them. Rules 1, 3 and 4 below
hold under any grading rules.

1. **Verify against the tree and the ticket.** Read the cited file and
   lines. Keep a finding only when the defect is real and the branch
   introduced or exposed it. Drop each false positive and speculative nit
   with a one-line reason, and keep the grade the reviewer gave it.
2. **Grade.** **Blocking** is an actionable defect the diff introduces or
   exposes, an unmet acceptance criterion, a violation of `REVIEW.md`'s
   blocking bar, or a Blocking verdict from the procedure's Client overlay
   or Rollback safety areas. **Non-blocking** is a minor improvement, a
   nit, or an out-of-scope observation.
3. **Hold each Non-blocking finding against the branch's docs.** Read the
   doc lines `git diff <base>...HEAD` adds or changes: pages, skills and
   their references, READMEs, help text. A finding whose broken behaviour
   one of those lines states as working is **Blocking** under
   Documentation claims, because the pull request would ship a doc it
   contradicts itself. For example, the code reads only the first 25
   issues a pull request closes, and a changed doc line says it counts
   every issue the pull request closes. Mark it `doc contradiction` and
   name the doc line: the caller clears it by fixing the code, or by
   changing the doc line to state what the code does.
4. **Keep the protected-path rows.** Each Protected paths row with
   approval `none` is a Blocking finding, whatever the reviewer returned.

Done when every finding is verified or dropped with its reason, and graded.

## 5. Return the result

Return to the caller, in this order:

1. The tier that ran, and each tier that failed before it with why.
2. The edge-case grid, every axis marked.
3. A verdict on each why note the request's Overlay lists: `kept`,
   `reopened` or `undone`. Each `undone` note is also a Blocking finding.
4. **Blocking** findings, then **Non-blocking** findings. Each has
   `path:line`, what breaks, and why it matters. A `doc contradiction`
   finding also names the doc line.
5. The dropped findings, each with its `path:line`, the defect it claimed,
   the grade the reviewer gave it and the one-line reason for the drop, or
   `none`.

One pass is the whole review: return the result, and start no second
review. The caller runs this skill again when its tree changes in a way
its own process says needs a new review.

Done when the caller has the result, and `git status` shows no edit this
review made.
