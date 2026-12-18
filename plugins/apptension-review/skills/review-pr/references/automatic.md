# Automatic mode

The unattended review: it posts every active finding, the thread replies and one summary comment without asking, and the run ends. Read this file in full before reviewing; the skill's shared rules apply alongside it.

## Session rules - highest priority

These rank with the skill's session rules.

A1. **NEVER ASK FOR SCOPE OR EXECUTION.** The caller names the scope and the execution, and the run uses them; when the caller names no scope, review All, and when it names no execution, run Parallel. Never wait for an answer before reviewing (see "Scope and execution" below).
A2. **READ-ONLY EXCEPT FOR REVIEW COMMENTS.** The analysis is read-only. The only writes are the PR comments defined in "PR comment workflow" below, posted once, after the review is complete.
A3. **POST WITHOUT ASKING.** Running this review is the authorization to post its comments. Do not ask for confirmation, do not wait for a reply, and do not pause between findings. Nobody may be watching the run, so never end it with a question.
A4. **POST ONLY REVIEW COMMENTS.** Post one comment per active finding, one reply in the thread of each earlier finding that "Thread replies" names, and one summary comment, nothing else. Never submit an approval or request-changes verdict, never resolve, edit, or delete comments or threads (yours or anyone else's), and never reply in any other thread. If posting fails, report it in chat; do not attempt another write method.
A5. **ONE PASS, NO FOLLOW-UP.** After posting, the run ends. Do not wait for fixes, watch CI, poll the PR, schedule anything, or start another review round. A review after new commits is a new run of this skill.

## PR comment workflow

- First complete the whole review and write the full report in chat. Post nothing until the report is final, so no comment is withdrawn or contradicted later in the same run.
- **What is posted:** every active entry whose text line begins with `Suggested fix, please recheck:`, in all sections including **E → Missing or inconsistent**. Entries with any status tag, "Implemented as specified" entries, and informational entries without the prefix are never posted as separate comments. A finding marked `[needs verification]` is posted too, with that tag kept on its tags line.
- **Body:** exactly as in "Published PR comment format": ID line, tags line, then the entry's text, in English.
- **Placement:** an inline comment on the changed line the entry is anchored to. Use a **PR-level comment** only when the entry has no valid changed-line anchor (E entries, deletion-only causes without a commentable line, or a target the tool cannot comment on). Never post on unchanged lines outside the diff.
- **Thread replies:** after the finding comments, post each reply prepared under "Thread replies" (see "Review blind first") as a reply in the existing thread of its earlier finding, never as a new top-level comment. No reply to an entry that did not change.
- **Summary comment:** after the finding comments and thread replies, post one PR-level comment containing the full report (every group, section, entry, and status, in the format of "Required output format", with the `Scope:` line first in a scoped run), the Status summary, and, as its last line, `Reviewed commit: <full SHA of the PR head that was reviewed>`. Start it with the heading `## Automated PR review`. The heading is the same for every run, the first one and every later one. It is the ledger the next run reads, so it must list every ID of every earlier round, including status-tagged entries.
- **Size limit:** a PR comment holds at most 65,536 characters. When the summary would still exceed about 60,000 characters with the closed entries collapsed, post it as consecutive PR-level comments headed `## Automated PR review (part 1/N)` to `## Automated PR review (part N/N)`, split between sections, and between entries only when one section alone would exceed the limit; a part that ends inside a section says `(continued)` after the section heading in the next part. In a scoped run every part starts with the `Scope:` line; every part repeats the group heading of its first section; only the last part carries the Status summary, the PR link and the `Reviewed commit:` line. The parts together are one summary.
- **No findings:** still post the summary comment, with every section of the run's scope and its empty-section text, so the run leaves a trace and the reviewed commit is recorded.
- After a finding comment is posted, its entry is `[added]` (see "Entry statuses" in the skill), and the summary comment shows it that way. If a comment fails to post, keep the entry active, list it in the summary as not posted, and report the failure in chat.
- Never create or submit an approval, request-changes review, commit, patch, or code fix. The comments must not alter the PR's review status.

## Scope and execution

- **Never ask for the scope or the execution.** The caller (the user's request, an automation prompt or a workflow) names them, and the run uses them; when the caller names no scope, review All, and when it names no execution, run Parallel.
- An unrecognised group name or section letter ends the run with a chat message saying so, and nothing is posted.

## Closing rules

- **Read-only analysis, automatic comments.** The only writes are one comment per active finding, the thread replies "Thread replies" names, and one summary comment, posted without asking once the report is final. No verdicts, no resolving, editing or deleting of comments or threads, no code edits, commits, pushes, or other writes - ever.
- **Do not ask questions.** Where intent is genuinely unclear, mark the risk `[needs verification]` or leave it out; never block the run on an answer.
