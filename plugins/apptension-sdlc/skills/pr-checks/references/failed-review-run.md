# A failed review run

Read when `Automated Code Review` is red on the current head and the
error names no merge conflict.

## Recognise it

This procedure handles a failed bundled review workflow run (an Actions check
run, where `workflow` is non-empty in `pr status`). A red `Automated Code
Review` commit status (`workflow` is `""`) comes from the external review gate
when every named reviewer declares a `check` and all finished without passing,
or when `.ai/sdlc/overlay.yaml` is misconfigured: read its commit status
description and report it to the human instead of rerunning a workflow job.

For the bundled review workflow, the review failed on the current head and
posted no review for it: `Automated Code Review` is red, and `pr status` reads
`automatedReview.onHead` as `false`. Every other check can be green. No
round arrives, so nothing else in the review watch fires. `onHead` reading
`true` means the review posted and failed after it: go back to the CI
watch's debugging branch in `SKILL.md`.

## Handle it

1. **Find the run.** The red check's link in
   `gh pr checks <N> --json name,state,link` reads
   `.../actions/runs/<run-id>/job/<job-id>`.
2. **Check for a cancelled run.** GitHub creates a pull request's runs
   in push order as a rule but does not guarantee it, so a late run for
   an older head can cancel the current head's run.

   ```bash
   gh run view <run-id> --json conclusion,jobs \
     --jq '{conclusion, failed: [.jobs[] | select(.conclusion == "failure" and .name != "Automated Code Review" and .name != "Review / Review verdict") | .name]}'
   ```

   A `conclusion` of `cancelled` with an empty `failed` list means the
   run was cancelled before its review completed. The two jobs the
   filter leaves out failed only because of that. Rerun the whole run in
   step 4. Any other reading goes to step 3.
3. **Read the failed jobs' log**, and pick the job to classify by what
   the run holds:

   ```bash
   gh run view <run-id> --log-failed
   ```

   | The run holds | The run is | Classify the first failed job among |
   |---|---|---|
   | Jobs named `Review / <job>` | The PR's CI run, with the review's jobs inside it. Every job outside `Review / ` and `Automated Code Review` is a CI job | The `Review / ` jobs, passing over `Review / Review verdict` |
   | No `Review / ` job | The review workflow's own run | All its jobs, passing over `Automated Code Review` |

   The jobs passed over only report that another job failed, so their
   own lines name no cause.

   | The log's error | Class | Action |
   |---|---|---|
   | An HTTP 5xx from the code host or provider API, a timeout, a dropped connection or DNS failure | Infrastructure | Rerun, step 4 |
   | Merge conflicts | Names the PR | The mergeability watch's branch in `SKILL.md` |
   | The provider rejects the request: a missing or invalid credential, a 401 or 403, an exhausted quota | Names the PR's setup | Report to the human with the error line and the run link. Rerun nothing: a rerun repeats it |
   | `Review / validate-provider` says fork pull requests get no automated review | Names the PR's setup | Report it as for a provider error |
   | Anything the log does not place in a class above | Unknown | Report it as for a provider error |

   In a CI run where no `Review / ` job failed but a CI job did, read
   that CI job's failure through the CI watch's debugging branch in
   `SKILL.md`.
4. **Rerun, at most twice per run.** A CI job that failed on the diff
   goes to the CI watch's debugging branch first, and nothing reruns.
   The fix's push starts a new run, which reviews the new head. Rerun
   only when every failed CI job failed on infrastructure, or none
   failed.

   ```bash
   gh run view <run-id> --json attempt --jq .attempt
   gh run rerun <run-id> --failed
   ```

   A cancelled run from step 2 drops `--failed` and reruns whole,
   `gh run rerun <run-id>`, because its jobs were cancelled rather than
   failed. That rerun counts against the same limit. The run's
   `attempt` is the counter, so a resumed loop reads it rather than
   remembering it: attempt 1 or 2 may rerun, attempt 3 is two reruns
   spent. Rerun only once the current attempt has completed, then keep
   polling. Under the concurrency group `code-review-setup` installs, a
   rerun cancels no run, so it can sit queued while an older head's run
   finishes. A rerun repeats CI jobs too, the failed ones or every job
   of a cancelled run. Each attempt reviews the same head, so the
   publisher's same-head check keeps a rerun from posting a second
   review. A rerun that posts a review hands the round to the review
   watch in `SKILL.md`.
5. **Two reruns spent and still failing or cancelled** → report once
   and wait for the human: the error line from the last attempt, the
   run link, the attempt count, and that this head has no review round.
   The human decides whether to rerun again, wait out an outage, or go
   on without the round. Keep the mergeability and CI watches running
   meanwhile.

Done when a rerun posts a review for the head, a report from step 3 or
step 5 is with the human, or a failed CI job has gone to the debugging
branch.

## The round cap

**A failed run is never a round.** The cap counts posted reviews, so a
run that posted none consumes none of it, and the round it owed is
still owed. The out-of-work handoff cannot fire on it either: its
aggregate check is red, and the cap reads as exhausted only from
reviews actually posted. Read a failed run as work outstanding, never
as the automated pass being over.
