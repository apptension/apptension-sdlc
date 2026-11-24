# sdlc-tools

The mechanical steps of the SDLC skills as one standard-library Python
command-line tool, with one subcommand per operation. Each skill that owns an
operation bundles its own copy in `tools/sdlc-tools/` and calls it from the
repository it works in:

```bash
T=<the directory holding the skill's SKILL.md>/tools/sdlc-tools
uv run --project "$T" sdlc-tools --help
uv run --project "$T" sdlc-tools prune-worktrees --dry-run .
```

`--project` is how uv finds the tool from another directory. The first run
builds the package into `$T/.venv` with uv's built-in `uv_build` backend, so
it needs no network when uv is between 0.9.17 and 0.12.

## Commands

| Command | What it does | Called by |
|---|---|---|
| `prune-worktrees [--dry-run] [<repo>]` | Removes worktrees whose GitHub pull requests merged, then runs `git worktree prune` | `prune-worktrees` |
| `bindings [<repo>]` | Prints the `### Dev flow bindings` table of `CLAUDE.md` or `AGENTS.md`: each row present, absent or `unknown` | `run-preflight` |
| `tracker resolve <ref>` | Decides GitHub or Jira for a ticket reference from the `Issue tracker` row, with no network call, or returns the stop to put to the human | `run-preflight` |
| `repo check [<repo>]` | Checks the working tree is clean, allowing untracked design files, then runs `git fetch origin` | `run-preflight` |
| `ticket read <ref> --scratch <dir>` | Reads a GitHub issue with every comment, and downloads every screenshot into `<dir>` | `manage-github-issue` |
| `ticket state <ref>` | Reads open or closed, the pull requests that close the issue, and its Status on the `Board` row's project | `manage-github-issue` |
| `ticket handoff <ref>` | Finds the newest Plan handoff comment, with a split one joined and unwrapped | `manage-github-issue` |
| `scope hash <ref>` | Hashes the ticket body as a Scope refined comment records it | `refine-scope` |
| `scope marker <ref>` | Finds the newest Scope refined comment, compares its hash, lists the comments after it, and judges the Plan handoff's freshness | `refine-scope` |
| `pr status <pr>` | Reads one poll of a pull request: mergeability, CI with inherited failures, every review thread and whether it is answered, the automated review rounds, and whether the pull request is settled | `pr-checks` |
| `board move <ref> <stage>` | Moves a GitHub issue's card to a stage's Status on the `Board` row's project, adding the card when the issue has none, and for `in-progress` sets the iteration covering today | `manage-github-issue` |

The `ticket` commands and `board move` work on GitHub issues only, and exit 2
on a Jira reference. They run `tracker resolve`'s checks first: a reference
the `Issue tracker` row accepts gets the Jira MCP call to make instead
(`jira_get_issue` for a read, `jira_transition` for a move), another Jira site
is a hard stop, and an unrecorded key, or any Jira reference under a GitHub
tracker, gets `tracker resolve`'s question. The `scope` commands read a Jira
ticket from a saved `jira_get_issue` response passed as
`--from-file <file>`, because the Jira token stays in the MCP server.

`board move` takes a stage as a slug: `in-progress`, `in-review`, `ready`
or `backlog`. Each slug matches the Status option of the same name, ignoring
case, through one function, `option_name` in `board.py`, so a per-repo
mapping of slugs to other column names belongs there. Every failed lookup or
write is part of the result, in its `say` lines, because a failed move never
stops a run.

`pr status` reads a pull request, whatever tracker holds the ticket. A
reference that is not a pull request, such as a ticket key or an issue URL,
exits 2 with a hint asking whether the ticket was meant. It reads every page
of every connection, and its `--help` states the rules it applies: which
failures are inherited from the base branch, when a thread is answered, and
when no automated review round can arrive.

Every command that reads a comment's label, such as `**Plan handoff**`,
takes the comment's first line, or the first line after a leading
`> [!NOTE]` attribution note and the blank lines below it, and matches the
bold label anywhere on that line. The newest comment is the one created
last.

`sdlc-tools <command> --help` gives each command's usage, output, exit codes
and an example that runs as written. A JSON command also takes `--schema`,
which prints the JSON Schema of its output. A group, such as
`sdlc-tools ticket --help`, lists its commands and the trackers it reads.

Every command shares the exit codes:

| Code | Meaning |
|---|---|
| 0 | Done. A JSON command prints its result on stdout |
| 1 | The tool failed: a `gh` or `git` error, or no network. Message on stderr |
| 2 | Wrong call: a bad argument or an unsupported tracker. `error:` and `hint:` lines on stderr |

### `prune-worktrees`

The sweep prints one line per worktree: `<path>: removed`, or
`<path>: kept: <reason>`, where the reason names the rule that kept it.
`--dry-run` prints the same lines, then `dry run: no worktree removed`,
and removes nothing. It is the one command whose output is text, so it has
no `--schema`.

Open, closed-without-merge, and no-PR worktrees stay. The current
worktree, any dirty worktree, and any locked worktree stay even if
merged. A worktree is dirty when it holds a change, an untracked file,
or an ignored file outside `node_modules/`, `.venv/` and the Python
cache directories, which every checkout rebuilds. An open PR wins.
Otherwise the newest created PR for the branch is the one that counts,
and a merged PR only removes the worktree when the branch tip still
matches that PR's head. A failed `gh` call, or a failed `git worktree list`
or `git worktree prune`, exits 1 with the error on stderr.

## The deps gate

`scripts/check-deps.sh` and `scripts/check-deps.ps1` run before uv is known
to exist, so they sit outside the Python package:

```bash
bash "$T/scripts/check-deps.sh" [--github]
powershell -ExecutionPolicy Bypass -File "$T\scripts\check-deps.ps1" [-GitHub]
```

They check uv at or above `required-version` in `pyproject.toml`,
`uv python find '>=3.12'`, and git, plus gh and `gh auth status` with
`--github`, which a caller passes when the run uses GitHub for the ticket or
the pull request. Every tool present prints one `ok:` line and exits 0. Otherwise
each missing tool gets one line, `<tool>: <problem>. <how to fix>`, and the
script exits 1. An unknown argument exits 2. Invoke them through `bash` and
`powershell`: a bundled copy carries no executable bit.
