# Mine the history

Read at step 2. Find the mistakes agents keep making in this repo, from
what the repo and its sessions recorded.

A **mistake class** is one kind of mistake: the same wrong import, the same
skipped step, the same broken invariant. A class counts once it happened
twice. One occurrence is an anecdote and stays out of the report.

## Sources

Read the sources in this order. A source that fails to read is named in the
report's **Not run** group with its error.

### Git history

Read the last six months on the default branch, or the whole history when it
is shorter. Name the branch: the checkout may sit on a feature branch. Run
the fetch only on the git yes `SKILL.md` step 1 asked. On a no, skip it and
name the date of the last fetch in the report.

```bash
git fetch <remote>
git log <remote>/<default branch> --since=6.months --format='%h %ad %an %s%n%b' --date=short
git log <remote>/<default branch> --since=6.months -i --grep='revert' --format='%h %s'
git log <remote>/<default branch> --since=6.months --name-only --format='--%h %ad %s' --date=short
```

Look for:

- reverts, and the commit each one reverts;
- a fix commit landing within a few days of the change it fixes, on the
  same files;
- commits an agent wrote, by a `Co-authored-by` trailer or a bot author,
  that a human commit then corrected;
- the same file or symbol corrected in several unrelated changes.

### Review threads

Under a GitHub `Code host`, read the inline review comments on the last 30
merged pull requests:

```bash
gh pr list --state merged --limit 30 --json number,title,author
gh api --paginate "repos/<owner>/<repo>/pulls/<N>/comments" \
  --jq '.[] | {path, line, user: .user.login, body}'
```

A comment asking for the same correction on several pull requests is a
class. A comment a review bot posts on every pull request about one rule is
a class, and also evidence that the rule has no earlier enforcer. Another
code host: read its review comments with its own CLI, or name the source as
unavailable.

### Past agent session transcripts

The transcripts sit on the operator's machine, outside the repo. Ask once
before reading any of them:

> Past agent sessions in this repo show where agents went wrong. Read the
> session transcripts this machine keeps for it? I quote no secret from
> them, and cite each one by file and date. (yes / no, enter accepts no)

A no names the source under **Not run**, as declined. On a yes, read the
transcripts whose working directory is this repo or one of its worktrees:

| Harness | Where it keeps them |
|---|---|
| Claude Code | `~/.claude/projects/<the checkout's absolute path, each / and . replaced by ->/*.jsonl` |
| Codex | `~/.codex/sessions/**/*.jsonl`, filtered by the `cwd` each file records |
| Another harness | Its own session store, when it keeps one. None: name the source as unavailable |

Read the newest sessions first, up to 50. Look for:

- the human correcting the agent: "no, use", "not that", "I told you",
  "again";
- an edit the agent made and then reverted in the same session;
- a command that failed and passed only after an extra flag, variable or
  earlier step;
- a long search for a value one file or one command should have given.

Cite a session by its file name and date, with a one-line paraphrase.
Quote no token, key, password or connection string, even one that appears in
the transcript. A transcript line that carries one is itself a finding under
the environment layer: secrets reach transcripts.

## Group the mistakes

Group the occurrences from every source into classes. Each class carries:

- a name for the mistake, in the repo's terms;
- every occurrence, cited: commit SHA, pull request and comment, session
  file and date;
- the code each occurrence touched, by `path`, which step 3 reads first.

Done when every occurrence belongs to a class or is set aside as a one-off.
