# A failed review run

Read when `Automated Code Review` is red on the current head and the
error names no merge conflict.

## Recognise it

The review workflow failed on the current head and posted no review for
it: `Automated Code Review` is red, and no `github-actions[bot]` review
names the head commit. The Review-comment query carries no commit, so
read it here:

```bash
gh pr view <N> --json headRefOid,reviews \
  --jq '.headRefOid as $h | [.reviews[] | select(.author.login == "github-actions" and .commit.oid == $h)] | length'
```

`0` is this case. Every other check can be green. No round arrives, so
nothing else in the review watch fires. A count above `0` means the run
posted its review and failed after it: go back to the CI watch's
debugging branch in `SKILL.md`.

## Handle it

1. **Find the run.** The red check's link in
   `gh pr checks <N> --json name,state,link` reads
   `.../actions/runs/<run-id>/job/<job-id>`.
2. **Read the failed jobs' log**, and classify the error of the job
   that failed first. The aggregate job only reports that another job
   failed, so its own line names no cause:

   ```bash
   gh run view <run-id> --log-failed
   ```

   | The log's error | Class | Action |
   |---|---|---|
   | An HTTP 5xx from the code host or provider API, a timeout, a dropped connection or DNS failure | Infrastructure | Rerun, step 3 |
   | Merge conflicts | Names the PR | The mergeability watch's branch in `SKILL.md` |
   | The provider rejects the request: a missing or invalid credential, a 401 or 403, an exhausted quota | Names the PR's setup | Report to the human with the error line and the run link. Rerun nothing: a rerun repeats it |
   | Anything the log does not place in a class above | Unknown | Report it as for a provider error |

3. **Rerun the failed jobs, at most twice per run.**

   ```bash
   gh run view <run-id> --json attempt --jq .attempt
   gh run rerun <run-id> --failed
   ```

   The run's `attempt` is the counter, so a resumed loop reads it rather
   than remembering it: attempt 1 or 2 may rerun, attempt 3 is two
   reruns spent. Rerun only once the current attempt has completed, then
   keep polling. A rerun that posts a review hands the round to the
   review watch in `SKILL.md`.
4. **Two reruns spent and still failing on infrastructure** → report
   once and wait for the human: the error line from the last attempt,
   the run link, the attempt count, and that this head has no review
   round. The human decides whether to rerun again, wait out an outage,
   or go on without the round. Keep the mergeability and CI watches
   running meanwhile.

Done when a rerun posts a review for the head, or a report from step 2
or step 4 is with the human.

## The round cap

**A failed run is never a round.** The cap counts posted reviews, so a
run that posted none consumes none of it, and the round it owed is
still owed. The out-of-work handoff cannot fire on it either: its
aggregate check is red, and the cap reads as exhausted only from
reviews actually posted. Read a failed run as work outstanding, never
as the automated pass being over.
