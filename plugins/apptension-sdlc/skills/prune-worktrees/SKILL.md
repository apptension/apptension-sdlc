---
name: prune-worktrees
description: Worktree pruning, called by implement-issue and pr-checks. Removes worktrees whose pull requests merged, sweeping from the current checkout or from the main checkout.
---

# Prune worktrees

A worktree whose pull request merged stays on disk until something removes
it. Claude Code passes every worktree to its sandbox deny list as bash
arguments, so a long list passes the OS command-length limit and every bash
call fails.

## Prune merged worktrees

The one operation. The caller names the checkout to sweep from.

| Checkout | Called when |
|---|---|
| `current` | `implement-issue` step 3, before the branch or worktree is created |
| `main` | `pr-checks`, when the pull request merged |

1. Go to the checkout. `current`: stay where the session is. `main`: move
   to the main checkout, so the sweep can remove the worktree the session
   ran in:

   ```bash
   MAIN=$(git -C "$(git rev-parse --git-common-dir)/.." rev-parse --show-toplevel)
   cd "$MAIN"
   ```

2. Run the sweep. The runtime is `sdlc-tools`, in `tools/sdlc-tools/`
   beside this `SKILL.md`. Its `prune-worktrees --help` holds the arguments,
   output and exit codes:

   ```text
   T=<the directory holding this SKILL.md>/tools/sdlc-tools
   REPO=$(git rev-parse --show-toplevel)
   uv run --project "$T" sdlc-tools prune-worktrees "$REPO"
   ```

   When `git worktree list` shows worktrees this session did not create,
   such as other sessions' on a shared host, run the same command with
   `--dry-run` before `"$REPO"` first. The dry run prints the lines the
   sweep would print and removes nothing. Read them, then run the sweep.

3. Report the sweep's lines to the human. The sweep prints one line per
   worktree: `<path>: removed`, or `<path>: kept: <reason>`.

Done when the sweep exits 0 and its lines are reported. A worktree that
`git worktree remove` fails on gets a `kept: remove failed` line, and the
sweep goes on to the next one. Exit 1 is a failed `gh` call, or a failed
`git worktree list` or `git worktree prune`, with the error on stderr. Exit 1
is this operation's failure: report it and the lines printed before it to
the caller.
Exit 2 is a wrong call, a defect in this skill's command: report the
`error:` and `hint:` lines to the caller as the operation's failure.

The sweep removes a worktree when its current GitHub pull request merged
and the branch tip still matches that pull request's head. It keeps open,
closed-unmerged and no-PR worktrees, and the current, dirty and locked ones,
merged or not. A worktree is dirty when it holds a change, an untracked
file, or an ignored file outside `node_modules/`, `.venv/` and the Python
cache directories. Then it runs `git worktree prune`.

A kept line names the rule that kept the worktree: `main checkout`,
`current`, `locked`, `prunable`, `no branch`, `no merged pull request`,
`branch tip moved`, `holds changes or ignored files`, `status unreadable`,
`remove failed: <git error>`, or `pull request lookup failed: <gh error>`,
the last line before the sweep exits 1.

When `tools/sdlc-tools/pyproject.toml` is absent from this skill's
directory, say so in one line and report done: this run skips the sweep.
Only the runtime applies the keep rules above, so every worktree stays in
place, with no `git worktree remove` run by hand.
