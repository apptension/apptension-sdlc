---
name: pr-checks
description: Use right after opening a draft PR in this repo (the tail of the draft-PR step in dev-flow or implement-issue) to start watching CI and review feedback and auto-fix what it can. Trigger on intent like "draft PR is open, keep watching", "monitor this PR", or "watch CI and review comments".
requires:
  - id: verification-workflow
    label: Verification suite running on every pull request
    area: ci
    confirm: true
    detect:
      matches: 'pull_request(_target)?:'
      in: .github/workflows
    intent: >-
      Every pull request runs the repo's own build, lint, and test
      commands before a human reviews it, so mechanical failures are
      caught automatically instead of costing reviewer time or slipping
      into the default branch unnoticed.
    grants:
      - Read-only checkout access to build and run the repo's own
        commands — this workflow only reports pass/fail status, so it
        needs no write scope to the repository, its issues, or its pull
        requests.
---

# Automated PR checks: review and autofix

What happens between `dev-flow` opening a draft PR and a human merging
it: automated checks, automated review, and two flavours of autofix. This
process is repo-agnostic; every concrete value it needs comes from the
repo's `CLAUDE.md`, under "Dev flow bindings" (or a dedicated "PR checks
bindings" section if the repo keeps them separate).

If that section is absent, say so and suggest the `setup` skill
rather than guessing the values — a guessed default branch or
verification command is worse than a stopped flow.

## Automated checks

CI runs every affected command from the repository's verification binding. A
command whose inputs cannot have changed may report skipped, never passed.

## Automated review

In a repo whose bindings name an `Automated reviewer`, one
provider-selected workflow reviews every pull request, drafts included,
and posts at most one review per head SHA through a trusted publisher. A
repo with `Automated reviewer` `unknown` has no such workflow, no rounds
and no `Automated Code Review` check: the CI watch reads its other checks,
the review watch answers every reviewer's threads as usual, and the
handoff's signals cover a reviewer started by a `Manual review trigger`.
What the monitor needs to know about the workflow:

- The cap is 3 completed `github-actions[bot]` reviews per PR unless
  the operator raised it via the `AUTOMATED_REVIEW_ROUNDS` repository
  variable. A capped-out PR gets no further automated rounds; do not
  wait for one.
- A review's outcome is `reviewed`, `skipped`, or `failed`. `skipped`
  and `failed` explain themselves in the review body; `failed` is a
  problem with the review run, not with the PR. A review that fails
  before it posts anything leaves only a red aggregate check; the CI
  watch below routes it.
- Later rounds read earlier findings and their reply threads. Reasoned
  pushback on a finding's inline thread counts as addressed without a
  code change, so answering a review comment is a real action, not a
  formality. See the loop's review watch below.
- A later round resolves the threads it confirms addressed, through the
  same trusted publisher. So an open `github-actions[bot]` thread is
  live feedback and a resolved one is settled, which is what makes the
  unresolved count worth reading. A thread the round re-filed a finding
  on stays open, and the loop never resolves a thread itself — that
  verdict belongs to the reviewer or the human.
- A repeat review of an unchanged head is suppressed. After a push,
  expect a fresh round (cap permitting) once that push's CI jobs
  finish.
- The review runs inside the PR's CI run. The CI workflow calls it once
  the CI jobs in the call's `needs:` finish, whatever their outcome, and
  the review's jobs show in that run as `Review / <job>`.
- Branch protection watches one stable aggregate check,
  `Automated Code Review`, whatever the provider. A job in the CI
  workflow reports it once the review ends.
- The CI workflow's call pins the review to the integration branch, so
  a PR's review runs that branch's copy and the PR's own edits to the
  review take effect after merge. A call that names `./` runs the PR's
  own copy, which is how an install stands until `code-review-setup`
  pins it.

**The loop never branches on which provider is configured.** It reads the
reviews a trusted publisher posts as `github-actions[bot]` and the one
aggregate check named above, and both are the same under every provider.
So the binding below names where the repo records its reviewer rather
than which one it is: a loop that hard-coded a provider would be wrong in
every repo configured the other way, and would go stale the day a repo
switched.

Installing or changing this machinery is the `code-review-setup`
skill's job, including the provider selection, credentials, and the
security shape of the workflow. This skill only watches what it posts.

## Lightweight autofix (CI side)

Where the repo's configured reviewer provides them, review comments carry
"Fix this" links: under Claude that is `claude-code-action`'s
`include_fix_links` option, on by default, and clicking one opens a
session pre-loaded with the finding's context. Treat their absence as a
property of the configured reviewer rather than a fault. Either way this
is manual — a human has to click — not autonomous. The autonomous
mechanism is the monitor/fix loop below.

## Autonomous monitor/fix loop (session side)

**Trigger.** Immediately once the draft-PR step completes
(`implement-issue` step 10, run on its own or by `dev-flow`) — in the
same session, right after it attempts the board-card or Jira-ticket move to
In review, whether or not that move actually happens. A missing board, an
`unknown` board row, and a Jira `Tracker statuses` row recording `In review`
as `none` are all no-op outcomes of that attempt, not reasons to wait for
one — the loop starts regardless. Not a separately-requested action.

**Prerequisites.** The repository bindings above are the precondition, and
their absence stops the loop. `superpowers` is a mode, not a precondition.
Its CI-failure and
review-feedback branches call `superpowers` skills where they are
available, and state the same discipline inline where they are not. On the
normal path nothing extra runs here: the loop starts in the same session
that ran `dev-flow`, and step 2's pre-flight already recorded the mode.
Started on its own instead, pointed at an existing PR in a fresh session
where no pre-flight ran, the loop makes that same check before its first
poll, with `check-sdlc-plugins`'s `Check availability`; with
`check-sdlc-plugins` missing from the session, it stops and says
`apptension-sdlc` has to be installed in this harness. On `reduced` it
says once, before it starts polling, that `superpowers` is absent, that the
CI-failure and review-feedback branches will use their inline discipline,
and the line `check-sdlc-plugins`'s `Install path for this harness`
returns. Once, not per branch. The check's stop, a harness that cannot list
its own skills, is the one stop here: absent and unreadable are not the
same thing, and guessing would downgrade a session that has the full track.

**The tool.** Every read of the pull request runs `sdlc-tools`, which ships
in `tools/sdlc-tools/` beside this `SKILL.md`. When that directory is
absent, **stop** and say `apptension-sdlc` has to be reinstalled, because
the install is broken.

```text
T=<the directory holding this SKILL.md>/tools/sdlc-tools
uv run --project "$T" sdlc-tools pr status <N>
```

One run is one **poll**: mergeability, CI, every review thread, the
automated review rounds, and whether the pull request is settled, read on
one head. `uv run --project "$T" sdlc-tools pr status --help` gives every
output field and the rules behind it. Exit 1 means `gh` failed: the error
handling below covers it. Exit 2 is a wrong call: report its `error:` and
`hint:` lines.

**State**, kept in-session only, never persisted to disk: last-seen
mergeability; last-seen CI conclusion per check name; the inline review
threads this session has already answered; each section the human ruled
on, with the answer.

**Mechanism.** A harness that watches pull requests itself, such as
Auto-fix in the Claude Code desktop app, drives the loop with its events,
per [A harness monitor drives the loop](#a-harness-monitor-drives-the-loop).
Every other harness polls, with whatever it offers for "do something
periodically without blocking the human" — a background loop that waits
and re-checks, a dynamic wake-up scheduler, or equivalent. Not
prescribed, since it varies by harness; the requirement is periodic,
non-blocking, and bounded by the stop conditions below.

**Cadence.** When polling, every 2–5 minutes, not tighter — CI runs take
longer than that, and polling faster only burns API calls without new
information.

**Mergeability watch.** Act on `mergeable` first on every poll, before the
checks. A conflicted pull request gets no CI at all, so a loop that reads
only check status sees nothing running and waits for a run that will never
start.

- `MERGEABLE` → go on to the CI watch.
- `UNKNOWN` → GitHub is still computing, so it is not a conflict. Go on
  to the CI and review watches and read it again next poll. Only a poll
  that reads `MERGEABLE` can [hand off](#running-out-of-work-is-a-handoff).
- `CONFLICTING`, which `mergeStateStatus` reports as `DIRTY` → a failure
  to fix now, on the same footing as a red check. Merge the integration branch
  in with a plain merge commit:

  ```bash
  git fetch origin
  git merge origin/<integration-branch>
  # resolve every conflict, run the verification binding, commit the merge, push
  ```

  `<integration-branch>` is the branch the repo's bindings record, the
  one `implement-issue` step 3 branched from and `--base` named. Merge, never
  rebase, so the push stays a fast-forward and history stays intact. The
  push restarts CI and, cap permitting, a fresh review round; resume
  watching. This merge is an autofix, so the
  [safety rules](#safety-rules-the-loop-never-breaks) gate it like any
  other push: on a pull request this session did not open, or one
  another writer is working, report the conflict instead of merging.
- A conflict the loop cannot resolve, or a resolution that leaves
  verification red → `git merge --abort`, report the conflicting paths,
  stop and ask. A half-merged tree left behind is the one state a resumed
  loop cannot re-derive from the pull request.

**CI watch.** Act on `ci` from the same poll. `ci.state` reads `green`,
`pending`, `red` or `none`, and `ci.failing` lists the pull request's own
red checks, which the red branches below handle.
- `ci.state` `green` → stays quiet, keeps watching (a later push restarts
  CI). `pending` covers an `Automated Code Review` check that is absent or
  queued beside green CI checks.
  Once no further review round can arrive, green stops meaning "wait"
  and the loop hands off instead — see
  [Running out of work is a handoff](#running-out-of-work-is-a-handoff).
- `ci.state` `none` → the head has no check runs at all, which is how a
  conflicted pull request reads. Report it. A repo whose bindings record
  `CI provider` as `none` reads green here, since a human confirmed at
  `setup` that no CI runs.
- Each entry in `ci.inherited` → an **inherited failure**: the same check
  failed on the integration branch's latest commit. The pull request did
  not cause it and cannot fix it, so the loop leaves it alone and names it
  at the handoff. `ci.state` already counts it as passed.
- A red check whose every failure sits in files the branch does not touch
  → read the integration branch's log for those files before reproducing
  anything. The base may already hold the fix:

  ```bash
  git fetch origin
  base=$(git merge-base HEAD origin/<integration-branch>)
  git diff --name-only "$base" HEAD            # the files the branch touches
  git log --oneline "$base"..origin/<integration-branch> -- <file>...
  ```

  A failure sits in a file when its failing test, or the file its error
  points at, is that file. Any commit printed means the base changed one
  of those files after the branch forked: merge the integration branch in,
  verify and push, as
  [Every push goes out on a current base](#every-push-goes-out-on-a-current-base)
  says, then read the new run before debugging. No commits → the branches
  below.
- A red `Automated Code Review` whose error names merge conflicts → read
  mergeability again and take the mergeability watch's branch.
- Any other red `Automated Code Review` → read
  [references/failed-review-run.md](references/failed-review-run.md)
  before the debugging branch below. A review that failed without
  posting is not the diff's fault: it reruns after an infrastructure
  error or a cancelled run, at most twice, and it never counts as a
  round.
- A red on a suite the pull request body records as an environment-caused
  red (`implement-issue` step 7) → a real failure, the same as any other
  below. CI's run is the verdict that bar deferred to, so the local
  environment never explains it away. A CI run that skipped that suite is
  no verdict: the red stays unresolved, the loop cannot hand off, and it
  says so to the human, naming the suite and the skip.
- Any other failure → `superpowers:systematic-debugging`, or under reduced mode
  the discipline `implement-issue` step 7 states inline: find the cause before
  writing the fix. Then merge the integration branch in, produce the fix,
  verify locally, commit (Conventional Commits), push, resume watching,
  per [Every push goes out on a current base](#every-push-goes-out-on-a-current-base).
- A red docs check → the same footing as a red test. A docs check judges
  whether the pull request's docs kept up with its change:
  `check-docs-drift`, a repo-local skill that extends it, or a docs check
  of the repo's own. Read the explanation from the check's summary, or
  from `gh run view <run-id> --log-failed`. A judged `FAIL` names the
  behaviour the docs miss, or the path the docs invent: edit the docs it
  names, verify, commit, push. The fix is a docs change; the check's
  criteria and its workflow stay as they are. A `FAIL` that says the
  check produced no verdict names no docs; it is an infrastructure
  failure, handled like any other failure above. A judged `FAIL` that
  looks wrong gets the same rigor as a wrong review finding: say why in
  the pull request and ask the human, and change no docs to satisfy it.
  A docs check that exits 0 with a warning and no verdict, on a pull
  request that edits the check's own workflow, is green.

**Review watch.** Act on `threads` from the same poll: every inline
thread, resolved ones included, with every comment, its author and its
review state, and whether it is `answered`.
- **Only submitted reviews count.** `pr status` reads a comment only when
  its review was submitted, so an unsent draft never reads as live
  feedback. `threads.unknownState` lists each comment with no review state
  at all: surface it to the human rather than guess at it.
- **The body is a summary; the inline comments are the findings.** A body
  that summarises CI, or that names no findings, proves nothing about the
  round. A review opening "CI completed successfully" can still carry an
  inline comment on a correctness bug in a file the body never names. A
  round is clean only when `threads.unanswered` is empty. A thread the
  loop has answered stays unresolved until a later round confirms it, so
  it comes back in every poll in between, with `answered` true.
- **Every reviewer counts, not only the automated one.** A human's
  inline finding on this PR gets the same triage as the bot's; the
  trusted publisher's identity decides the round cap and the aggregate
  check, never whose feedback deserves an answer. Ignoring a person who
  took the trouble to review is the worse failure, and
  `receiving-code-review` already separates a partner's feedback from an
  external reviewer's.
- Every thread in `threads.unanswered` is the round's feedback → `superpowers:receiving-code-review` to triage. Its
  existing rigor applies unchanged, so it may push back rather than
  blindly implement a suggestion. Under reduced mode, keep that rigor by
  hand: judge each finding on its merits, answer a wrong one with the
  reasoned disagreement rather than a fix, and separate blocking findings
  from the rest before working any of them. A finding on a hot section
  goes to the human first, per
  [A section that keeps drawing findings](#a-section-that-keeps-drawing-findings).
  Then handle the round as a
  unit: when the round has a change to push, merge the integration branch
  in first, per [Every push goes out on a current base](#every-push-goes-out-on-a-current-base),
  then apply every agreed change to its whole class, per
  [Fix a finding's class](#fix-a-findings-class), via
  `superpowers:test-driven-development`, or test-first by hand under
  reduced mode, verify once, split the result
  into commits at the granularity below, push once, reply on every
  finding's inline thread, then advance the last-handled marker.
- **Reply on every finding's inline thread before the marker advances.**
  This is a step of addressing, not a courtesy after it. For each finding
  the round triaged, post a reply on that thread:
  - a fix names the addressing commit;
  - pushback is the reasoned disagreement;
  - a follow-up issue names the filed issue;
  - left undone names the `Left undone` line the finding was recorded as,
    for a non-blocking finding the human did not approve filing, or a
    finding on a section the human deferred.
  The last-handled marker advances only when every finding has that
  reply. A commit without an inline reply does not count as addressed.
  A PR conversation comment is not a substitute.

  Invoke `leave-github-comments` on every reply and every conversation
  comment the loop posts, and follow it: the attribution note opens the
  body. The reply below carries it.

  ```bash
  gh api --method POST \
    repos/<owner>/<repo>/pulls/<N>/comments/<comment_id>/replies \
    -f body='> [!NOTE]
  > 🤖 **<model> responding on behalf of <user>**

  Fixed in <sha>.'
  ```

  `<comment_id>` is the thread's `id` in `pr status`, its root comment's
  id, not the review id.

  A thread is answered once a reply from the pull request's author sits
  after the reviewer's last comment in it, and that ordering is also how
  the loop tells its handled threads from its open ones. **Own side, not
  own session.** GitHub stores who wrote a comment, never which session
  did, so a resumed loop can separate the reviewer from the authoring
  account and nothing finer. **A commit alone answers
  nothing**, because git carries no link from a commit to a thread: any
  push after the round sits after every reviewer comment, so a rule that
  accepted a commit would mark all open threads answered at once, even
  the ones the round never touched. That is the silent drop this section
  exists to prevent. Resolving a thread is never the loop's own move, so
  `isResolved` is still false the moment it answers; a later round
  resolves what it confirms addressed, which is the reviewer's verdict
  and not something to wait on before moving to the next round. A thread
  left silent is a finding the loop dropped, whatever the body said.
- **Verify once per round, not once per commit.** The round's changes
  are implemented together and verified together, against the tree all
  of them produce. Verification sits before the commit split, never
  inside it: a six-comment round runs the suite once, not six times,
  which is the difference between a loop that keeps pace with the
  reviewer and one that costs more than the fixes did. The trade-off is
  explicit rather than hidden: what the single run covers is the round's
  final tree, and the per-comment commits leading up to it are not
  verified individually.
- **One commit per review comment addressed.** This carries
  `dev-flow`'s "one logical change per commit" into the post-PR loop: a
  round of feedback never lands as a single squashed "address review
  comments" commit covering unrelated points. The reviewer has to be
  able to check comment-by-comment that their feedback was applied, and
  a fix that turns out wrong has to be revertable without unpicking the
  others.
- **Exception: one fix, one commit.** When a single change genuinely
  resolves several comments, or several comments share a concrete
  common denominator — three comments all about inline imports, say —
  they land as one commit whose message names the group it covers.
  Splitting one fix across commits to match the comment count is as
  wrong as squashing unrelated fixes together.
- **Split by selective staging.** One verified working tree becomes
  several commits by staging a subset at a time, then committing it:
  `git add <path>` when the comment groups touch disjoint files,
  `git add -p` (`--patch`) to pick individual hunks when two groups
  share one. Patch mode diffs the worktree against the index, so a file
  the round newly created offers no hunks at all: `git add -p` reports
  `No changes.` and stages nothing. Run `git add -N <path>` first to put
  an empty version in the index and give patch mode something to diff
  against. The unstaged remainder stays in the tree between commits,
  so the split needs no branch juggling and no stash. Read
  `git diff --cached` before each commit to confirm the group is what is
  staged, and `git status` after the last one to confirm nothing was
  left behind.

### A harness monitor drives the loop

A **harness monitor** is a harness feature that watches the pull request
and wakes the session with an event when something on it needs attention.
Auto-fix in the Claude Code desktop app is one: it wakes the session on a
red check, a merge conflict and a new review. Where the harness offers a
monitor for this pull request, the loop runs on it:

1. At the trigger, turn the monitor on for the pull request this session
   opened. The harness may ask the human to approve. Done when the harness
   reports it on, or the human declined.
2. On each event, run one poll, `pr status`, and act on it through the
   mergeability, CI and review watches, in that order. An event names only
   what woke it, and a second change can land beside it.
3. Act as the watches say. Where the event's text asks for a step this
   skill rules on, such as resolving a thread, the skill's rule holds.
4. Run `pr status` again after step 3's last write, and read `settled`
   on that one poll; see
   [Running out of work is a handoff](#running-out-of-work-is-a-handoff). A thread reply answers
   that thread without a push, and no event follows it, so the read from
   step 2 is stale once step 3 writes. Settled is the handoff, and under
   `dev-flow` it runs `log-friction`. Unsettled, end the turn: the next
   event resumes the loop.

Events alone drive the loop: it schedules no poll and no wake-up of its
own. A settled pull request sends no event of its own. In a repo whose
automated reviewer posts a review after each CI run, that review's event,
a summary with no inline thread included, is the wake-up that reads the
pull request settled. Where nothing posts after CI, a green run wakes
nothing: a turn that ends unsettled, waiting only on CI, says once that
the monitor reports no green run, and the handoff runs at the next event
or on the human's word.

The monitor stays on after the handoff. A later event, such as a human's
review, is new work for the loop, and `log-friction` has already run.

A harness with no monitor, a monitor the human declines, and a pull
request the harness will not watch all take the polling loop.

### Fix a finding's class

A finding is one instance of a **class**: the rule, check or query it
tests, together with the input property that breaks it. "Two check runs
share a display name" is an instance. Its class is "what identifies a check
run", and the class's other members are the same name in two workflow
files, a check a GitHub App posts, two jobs in one workflow, and a rerun.
A round that fixes the instance alone draws the next member from the next
round, one CI and review round per member. So fix the class in the round
that raises its first instance:

1. Name the class in one line.
2. List its members: every other input with the same property that
   reaches the same rule, in what the pull request changes.
3. Fix every member, test-first where the change is testable, in the
   finding's commit. A class whose members other threads already raised
   is the "one fix, one commit" case above.
4. A member in code the pull request leaves untouched is a non-blocking
   finding, per
   [Not every finding is worth blocking on](#not-every-finding-is-worth-blocking-on).
5. Reply on the thread with the class, the members fixed and the commit.

Done when every member in the pull request's changes is fixed, and every
other member is drafted for the human or recorded under `Left undone`.

### A section that keeps drawing findings

A **section** is the rule, paragraph, function or block that an earlier
round's fix changed. Judge it from the finding and that fix commit's diff,
since an outdated thread carries no line number. A section is **hot** once
two rounds in a row each raise a finding on it after that fix.

At the second of those rounds, after triage and before the merge or any
edit, ask the human once for that section. The whole round waits for the
answer, since it goes out in one push:

> Rounds <N> and <N+1> both raised findings on <section>, which round <K>'s
> fix changed:
> - <each finding on the section, one line, with its triage>
>
> Keep hardening <section>, or defer its findings to Left undone?
> (harden / defer)

Where the bindings record `Automated review blocks merge` as `yes`, add one
line before the question: a deferred finding's thread stays open until a
human resolves it, and the merge waits on it.

Record the answer on the pull request the moment it arrives, before the
merge or any edit, so a loop resumed at any later point reads it there:

| Answer | Record it | Every finding on the section, this round and later |
|---|---|---|
| Harden | Post a PR conversation comment, `<section>: keep hardening, the human's answer at round <N+1>`. It records state and answers no thread | Work it as any other finding. The section's question is settled for this pull request |
| Defer | Add a line per finding under `Left undone`, as [Not every finding is worth blocking on](#not-every-finding-is-worth-blocking-on) says, each naming the section | Reply on its thread with its `Left undone` line. It takes no fix and no push |

A round whose findings all sit on deferred sections pushes nothing, so the
newest review stays on the head and the loop can
[hand off](#running-out-of-work-is-a-handoff).

### Every push goes out on a current base

Every push the loop makes carries the integration branch as it stands:
a review round's fixes, a red check's fix, a docs fix, a base fix the
CI watch found. Before the first edit of the fix, while the tree is still
clean, merge the integration branch in:

```bash
git fetch origin
git merge origin/<integration-branch>
```

A merge into uncommitted changes either aborts or mixes the conflict
resolution into the fix, so the merge comes first. A conflict takes the
mergeability watch's rows: resolve and commit the merge, or
`git merge --abort`, report the conflicting paths, stop and ask. Then make
the fix and verify once, on the tree that holds both the merge and the
fix. Right before the push, `git fetch origin` once more. When the
integration branch moved, merge it again and verify again. One push
carries the merge and the fix.

So CI runs on the tree that would merge, and a failure the base already
fixed fails no check twice.

**No merge-only push.** The merge goes out with a fix and never alone.
A poll with nothing to push, such as a clean round, a round answered by
pushback alone, or an inherited failure, merges nothing. A merge-only push
starts another CI run and, cap permitting, another review round on a pull
request that was otherwise settled. The two merges that are the fix itself
stay: the conflict the mergeability watch merges in, and a red check the
base already fixed.

### The pull request is the state

The in-session state above is a cache, not the record. **Everything the loop
needs is derivable from the pull request itself**, and a loop that starts
without that cache re-derives rather than gives up:

| What the cache held | Where it is re-derived from |
|---|---|
| Last-seen conclusion per check | `ci.checks` in a fresh `pr status` |
| Which threads are answered | `answered` on each thread in a fresh `pr status`. A thread in `threads.unanswered` is still open, and is the case to re-triage |
| What has already been fixed | The commits on the branch since the PR opened, and their messages |
| Which sections the human ruled on | Two reads `pr status` leaves out: `gh pr view <N> --json body` and `gh api --paginate repos/<owner>/<repo>/issues/<N>/comments`, which pages through every conversation comment. Defer: the body's `Left undone` lines that name a section. Harden: a comment from the authoring side whose label line, the first line after any leading `> [!NOTE]` attribution note, reads `<section>: keep hardening` |

So a loop **re-diagnoses before it acts**: read the PR's current state, decide
what it is, and only then choose a branch. Never assume the state that was true
when the loop last ran.

This matters in three situations that all reduce to the same one:

- the loop is pointed at an existing PR in a fresh session;
- the session that started it ended and a human resumed it later;
- a session was closed on idle while the loop was waiting on an answer nobody
  had given yet.

The third is the one that turns this from a nicety into a requirement. A session
closes after roughly fifteen minutes of inactivity, and an active poll is not
inactivity, so a loop that keeps polling reaches CI's verdict wherever it runs.
What ends a session early is silence while waiting on a person. That answer can
arrive after the session is gone, so re-derive state from the pull request rather
than depending on in-session memory.

**Where the PR does not answer the question, say so rather than guess.** A
resumed loop that cannot tell what a round of feedback was asking, or which of
several failures it was mid-fix on, states what it reconstructed and what it
could not, and asks. An inferred goal acted on silently is worse than a question.

**A human's reply answers a thread too**, and that follows from reading the
authoring side rather than a session. It is the right outcome, not a rounding
error: a thread a human has engaged is no longer the loop's to re-litigate, and
re-triaging it would argue with its own author. The one case that needs care is a
thread answered from that side where the finding plainly still wants code. That
is the paragraph above, not an exception to it — the loop says what it found and
asks, rather than silently re-opening the thread or silently skipping it.

### Safety rules the loop never breaks

These bind on every path, and none of them is a judgment call:

- **Never make CI green by weakening what it checks.** Deleting an assertion,
  loosening a threshold, skipping a test, or excluding a path turns a red signal
  into a green one without fixing anything, and it is the single most damaging
  thing an autofix loop can do. If the honest fix is not available, the failure
  is surfaced to the human. A test that is *itself* wrong may be changed, but
  that is a reasoned change stated as one, not a way to get to green.
- **Never autofix a pull request the session did not open.** Pointed at someone
  else's PR, the loop reviews and reports; it does not push to a branch whose
  author did not ask for it. Rewriting a colleague's branch under them is not a
  favour.
- **One writer per pull request.** Before acting on a PR the session did not
  just open, check whether something else is already working it — a recent
  agent-authored commit, an in-progress marker, an open loop elsewhere. Two
  loops fixing one PR produce conflicting pushes and duplicated commits. When in
  doubt, report instead of writing.
- **A stale branch is diagnosed, not debugged.** A failure caused by the base
  moving on rather than by the diff is not a bug in the change, and
  `systematic-debugging` will burn a cycle discovering that. Read
  `mergeStateStatus` first, and the base's log for a failing file the
  branch does not touch, as the CI watch says. `DIRTY` is the conflict the
  mergeability watch merges in. `BEHIND` on a branch that still reads
  `MERGEABLE` blocks nothing: the next push of a fix brings the base in.
  With nothing to push, say so and let the human decide, per
  [No merge-only push](#every-push-goes-out-on-a-current-base).

### Not every finding is worth blocking on

A review round mixes findings that must be fixed with nits, low-severity
observations, and things that are genuinely out of scope for this PR. Treating
them alike makes the loop churn: it keeps working a PR that was ready, and the
reviewer waits on changes nobody needed.

So the loop **triages the round before working it**, which
`superpowers:receiving-code-review` already equips it to do. Under reduced
mode nothing equips it, so the triage is the loop's own job and the split
below is the whole of the instruction. Blocking findings are fixed in this
PR. A non-blocking one is never filed on its own: it goes to the human as
a drafted candidate — title, body, label under GitHub; summary,
description, and Epic under Jira, which has no label — per `issue-authoring`'s
gate, and only an explicit yes runs `gh issue create` or `jira_create_issue`.
One the human doesn't approve is named in the PR body's `Left undone`
field instead: fetch the current body, add the finding's line under that
section, and push the result with `gh pr edit <N> --body-file <path>` —
the field already exists for precisely this, and the edit is a PR-body
API call, not a commit.

Every finding still gets an inline reply on its thread. What changes is
that some replies are "filed as #N" under GitHub or "filed as
<ticket URL>" under Jira, others "left undone", and neither happens
without that approval. Deferring is a decision the loop states on the
thread, never a silence and never a PR conversation comment.

A deferral pushes nothing, and a round resolves threads only after a push,
so a deferred finding's thread stays open until a human resolves it. The
[handoff](#running-out-of-work-is-a-handoff) names each one.

**Stop conditions**, deliberately simple, no auto-idle heuristics: the
human explicitly says stop; the PR is closed or merged; the loop runs out of
work, below; the session ends — with
the caveat above that a session ending is not the work ending, and a resumed loop
re-derives its state rather than starting over.

When the stop is merge, invoke `prune-worktrees` from the `main` checkout,
after `log-friction` where the paragraph below runs it.
It reports done before the loop ends. A PR closed without merging leaves
its worktree in place. A session in a borrowed worktree, a linked worktree
that an orchestrator or the harness created for it, skips the prune and says
so once: the worktree's owner removes it, and sibling worktrees may belong
to other live sessions.

Under `dev-flow`, the loop runs `log-friction` once, at the handoff below or
at a merge, whichever comes first. On a merge it runs before
`prune-worktrees`, while the session is still in the worktree.

### Running out of work is a handoff

The pull request is **settled**, and the loop has nothing left to do, when
four things hold on the current head. `pr status` prints `settled: true`
when they all do, and `waitingOn` names each one that does not:

1. Mergeability reads `MERGEABLE`.
2. CI is green, counting every inherited failure as passed. The CI watch
   defines inherited.
3. Every inline thread is answered.
4. No automated round can arrive. The signals are below.

While a round can still arrive, green means keep watching, and the loop says
nothing.

**Read all four on one poll.** The base branch moves without a push to this
one, so a head whose checks went green an hour ago can conflict now, with
those checks still green. `pr status` reads them together.

**No round can arrive** when any one of these holds. `signals` lists each
one that does:

| Signal | Holds when |
|---|---|
| `review-on-head` | A submitted `github-actions[bot]` review is on the head commit. The review workflow suppresses a repeat review of an unchanged head, so the next round needs a push |
| `cap-exhausted` | The count of submitted `github-actions[bot]` reviews reaches `AUTOMATED_REVIEW_ROUNDS`, or 3 where the variable is unset |
| `manual-trigger` | The bindings record a `Manual review trigger`. A round starts only on that comment, and only the human approves posting it |
| `no-automated-reviewer` | The bindings record `Automated reviewer` as `unknown`, and no `Manual review trigger`. `setup` writes `unknown` when it confirms no automated-review workflow |

An exhausted cap and a review already on the head both look like a healthy
green. Nothing turns red, and nothing announces that the automated pass is
over. So the loop says it, once:

- the pull request is ready for human review and merges cleanly into the
  integration branch;
- what was verified;
- what was deferred, and where it is tracked;
- each deferred finding's thread still open, for the human to resolve;
- each inherited failure by check name, red on the integration branch too.

Then the loop stops. With a `Manual review trigger` row, the message ends
with one question instead:

> Post `<the row's comment>` to start another review round? (yes / no)

On yes, post the comment with `gh pr comment <N> --body '<comment>'` and
resume watching. The trigger is a bot command, so it goes out exactly as
the row gives it, with no attribution note. The posted trigger is
**outstanding** until the account the row names submits a review after
that comment, and `manualTrigger.outstanding` reads it: a review from
anyone else leaves it outstanding. `null` there means the row names no
account, so the trigger stays outstanding until the human says the round
arrived. While it is outstanding, `signals` is empty: the previous review
still sits on the unchanged head, so the review-on-head signal would hand
off before the requested round lands. On no, the loop stops.

Undrafting and merging stay human actions under the non-goals below. The
handoff is a message, not a state change. It hands the pull request to the one
person who can move it next.

The worktree survives this stop. Pruning is keyed to the merge above, and a
pull request handed to a human has not merged — the branch still needs its
checkout.

**Non-goals**, mirroring `dev-flow`'s existing ones: never merges the
pull request; never takes the PR out of draft; no force-push or history rewrite — plain
commit and push only; never applies feedback blindly. A merge commit
that brings the integration branch in is a plain commit and push, so
the mergeability watch and the merge before each push stay inside these.

**Error handling.** The repo's CLI being unauthenticated or rate-limited
→ surface to the human, pause rather than crash. A CI failure the agent
cannot fix (flaky infra, external outage) → bounded retries, then
surface to the human instead of looping forever. A push rejected as
non-fast-forward → the remote branch holds commits this checkout lacks.
`git fetch origin`, read who wrote them: another loop working the PR is
the one-writer rule's case, so report it. Only on a pull request this
session opened, with no other writer on it, merge `origin/<branch>` in
with a plain merge commit, resolve, re-verify, push.
Force-push is never the way through; a conflict the loop cannot resolve
→ `git merge --abort`, stop and ask.

## Bindings this process needs per repo

| Binding | This repo's value |
|---|---|
| Pull request poll | `sdlc-tools pr status <N>`, from this skill's `tools/sdlc-tools/` |
| Automated reviewer | Whatever the repo's `Automated reviewer` binding records, which `setup` writes and `code-review-setup` configures. The loop reads it to report what reviewed a round, never to choose a code path |
| Manual review trigger | Optional. The comment that starts a review round in a repo whose reviewer runs only on request, posted only on the human's OK, and the account whose review answers it. The handoff reads it; an absent row leaves the other signals |
| Interactive review skill | `apptension-review:code-review` |
