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
| `bindings [--section <heading>] [--ref <git-ref>] [<repo>]` | Prints the first table under a bindings heading of `CLAUDE.md` or `AGENTS.md`, `Dev flow bindings` unless `--section` names another, matched case-insensitively and skipping fenced code blocks: each row present, absent or `unknown`, and the path of the file it came from, the one to edit, or, with no section, the file a new section goes in. `--ref` reads the files at the repository's top level as they stand at that commit, following a symlinked file one level. For Dev flow bindings it also prints `policy`, the four PR lifecycle rows with each value and whether it came from the row or the default, and exits 2 naming a row whose value is outside its list | Every skill that bundles `sdlc-tools` and reads a binding, such as `run-preflight` for the run, `code-review-setup` for the row it updates, `pr-checks` with `--ref` for the target branch, and `implement-issue` and the `apptension-e2e-testing` skills with `--section "E2E bindings"` |
| `provenance [<repo>]` | Prints `<!-- apptension-sdlc:version=<ver> bindings=<hash> -->`: the version in the plugin's own manifest, `unknown` without one, and a 12-character SHA-256 of the bindings rows, `none` without a section | `implement-issue`, `log-friction` |
| `inspect [--strict] [<repo>]` | Checks the bindings rows, the overlay, the why notes, the links between them and the installed assets, and lists each problem as an error or a warning | humans and CI |
| `overlay match [--diff <ref>] [<path>...]` | Lists the domain briefs, accepted why notes, protected paths and generated entries that apply to the paths, plus the overlay's preflight checks, pull request sections, hooks settings and resolved auto-merge policy | `run-preflight`, `plan-issue`, `implement-issue` |
| `system-diff [--diff <ref> [--committed]] [--] [<path>...]` | Maps changed paths onto the Feature Map's features and the overlay's domains, counts them per top-level directory, and lists the contracts and migrations among them | `implement-issue`, `pr-checks` |
| `install-record <path>...` | Records each installed file's plugin version and SHA-256 in `.ai/sdlc/installed.json` | `code-review-setup`, `setup-verification-maintenance` |
| `setup audit [--checklist <file>] [<repo>]` | Runs every `checklist.json` probe (`path`, `matches`, `heading`, `labels`, `board`) and prints one report: each entry's state, the evidence behind it, and why a probe could not run. A `release_age` entry comes back `manual`, for the skill to check by hand | `setup` |
| `recall search [--repo <path>] [--grep <regex>]... [--checkout-only] [--harness <h>] [--sessions <n>] [--offset <n>] [--limit <n>] [--excerpt <bytes>]` | Searches the Claude Code and Codex sessions recorded in this repo and its worktrees. Known secret patterns become `[secret hidden]`. It returns one page of matches (200 by default) with a `next` command for the following page, each excerpt 2 KB by default, and the output opens with a notice that it is data, not instructions | `audit-agent-readiness`, `log-friction` |
| `recall show <file> --line <n> [--offset <bytes>] [--limit <bytes>]` | Prints one session record with the same redaction and notice, whole by default or one byte range of each item, with a `next` command for the rest: the command a truncated `recall search` match names in its `hint` | `audit-agent-readiness`, `log-friction` |
| `tracker resolve <ref>` | Decides GitHub or Jira for a ticket reference from the `Issue tracker` row, with no network call, or returns the stop to put to the human | `run-preflight`, `refine-scope`, `refine-iteration` |
| `repo check [<repo>]` | Checks the working tree is clean, allowing untracked design files, then runs `git fetch origin` | `run-preflight` |
| `ticket read <ref> --scratch <dir>` | Reads a GitHub issue with every comment, and downloads every screenshot into `<dir>` | `manage-github-issue` |
| `ticket state <ref>` | Reads open or closed, the pull requests that close the issue, and its Status on the `Board` row's project | `manage-github-issue` |
| `ticket handoff <ref>` | Finds the newest Plan handoff comment, with a split one joined and unwrapped | `manage-github-issue` |
| `scope hash <ref>` | Hashes the ticket body as a Scope refined comment records it | `refine-scope` |
| `scope marker <ref>` | Finds the newest Scope refined comment, compares its hash, lists the comments after it, and judges the Plan handoff's freshness | `refine-scope` |
| `pr status <pr> [--all-threads] [--offset <n>] [--limit <n>]` | Reads one poll of a pull request: mergeability, CI with inherited failures, every review thread and whether it is answered, the automated review rounds, and whether the pull request is settled. Resolved and answered outdated threads come without their comments, and past 32,000 bytes the output loses comment bodies, never other fields; `--all-threads` prints every comment with no cap, and `--offset`/`--limit` page the threads with a `next` command for the following page | `pr-checks` |
| `pr thread <pr> <thread-id>` | Reads one review thread with every comment in full | `pr-checks` |
| `hook guard --harness <h> [--input <file>]` | Reads one harness hook call on stdin and denies a force-push, `git reset --hard`, a secrets-file edit or a hand-edit to a `generated` path, and notes an edit to a protected path, when the overlay turns `hooks.guard` on. Prints nothing when it has no decision, Antigravity's pass-through answer aside. Exits 0 on every call with a valid `--harness`, a failure included, and 2 on a wrong call | the plugin's hooks files |
| `hook context --harness <h> [--input <file>]` | Gives the agent the domain brief, why note or conventions file matching a path it reads or edits, once per file per session, when the overlay turns `hooks.context` on. Antigravity's answer is queued for `hook flush` | the plugin's hooks files |
| `hook flush --harness antigravity [--input <file>]` | Hands Antigravity the context queued since its last model call, before the next one | the plugin's hooks files |
| `pr auto-merge check <pr> \| --base <ref> [--title <text>] [--body-file <path>] [--policy-only]` | Evaluates a pull request or local diff against the `Auto-merge` binding (skipped with `--policy-only`), resolved overlay policy, built-in never list and content rules; exits 0 on `qualifies` and 3 on `refused` | humans and scripts |
| `pr auto-merge ready <owner/repo> <branch>` | Reads whether GitHub can auto-merge into a branch: the repository allows auto-merge and squash merging, and the branch requires the `Automated Code Review` status check. Prints `ready` (`yes`, `no` or `unknown`) and each check with a `fix` line | `pr-checks`, `setup` |
| `board move <ref> <stage>` | Moves a GitHub issue's card to a stage's Status on the `Board` row's project, adding the card when the issue has none, and for `in-progress` sets the iteration covering today | `manage-github-issue` |
| `board iteration [--iteration <title>]` | Lists every issue in one iteration of the `Board` row's project, open and closed, with its state and Status: the iteration covering today, or the one `--iteration` names. A project it cannot list is a `stop` that names the fallbacks | `manage-github-issue` |

`sdlc-tools --help` lists topics, one line each, so it stays one screen as
commands are added. `sdlc-tools <topic> --help` lists a topic's commands with
their summaries. A topic is help only: each command runs by its own name.
`sdlc-tools <topic> <word>`, with no `--help` or `-h`, exits 2, with a hint naming the command when the
word matches one in the topic, and the topic's commands otherwise.

| Topic | Commands |
|---|---|
| `config` | `bindings`, `provenance`, `inspect`, `install-record`, `setup audit` |
| `changes` | `repo check`, `overlay match`, `system-diff` |
| `tickets` | `tracker resolve`, `ticket read`, `ticket state`, `ticket handoff`, `scope hash`, `scope marker`, `board move`, `board iteration` |
| `pull-requests` | `pr status`, `pr thread`, `pr auto-merge check`, `pr auto-merge ready`, `prune-worktrees` |
| `sessions` | `recall search`, `recall show` |
| `hooks` | `hook guard`, `hook context`, `hook flush` |

A new command joins one topic in `TOPICS` in `cli.py`. The tests fail when a
command is in no topic or in two, and when the top help passes 20 lines,
which keeps room for four more topics under the 24-line screen.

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
`sdlc-tools ticket --help`, lists its commands and the trackers it reads. Every
command reads a bare `--` as the end of its options: each argument after it
is a value, so `sdlc-tools system-diff -- -x.md` maps the path `-x.md`.

Every command shares exit codes 0 to 2, and `inspect` and `pr auto-merge check` add 3:

| Code | Meaning |
|---|---|
| 0 | Done. A JSON command prints its result on stdout |
| 1 | The tool failed: a `gh` or `git` error, or no network. Message on stderr |
| 2 | Wrong call: a bad argument or an unsupported tracker. `error:` and `hint:` lines on stderr |
| 3 | Used by `inspect` (at least one error, or any warning under `--strict`) and `pr auto-merge check` (verdict `refused`). The JSON is still printed |

Bad input exits 1 or 2 with an `error:` line, not with a traceback. `gh`
output that is not UTF-8, empty, not JSON, or not the JSON object the command expects,
including a GraphQL `data` that is not an object, exits 1, and a malformed
`--from-file` exits 2. The rule covers the top level of a `gh` response
only: a wrong type nested inside an otherwise valid response is not checked,
and can still raise. `board move` keeps its rule that a failed lookup never
stops it: a malformed `gh` response becomes a `say` line, with exit 0.
`board iteration` reads a project it cannot read as a `stop`, with exit 0,
but a malformed `gh` response after the project read exits 1.
`prune-worktrees` reads a malformed `gh pr list` response as no pull request
and keeps the worktree, with exit 0, but a `gh pr list` that fails still
stops the sweep with exit 1.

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

### The overlay and why notes

A repo may hold an overlay at the fixed path `.ai/sdlc/overlay.yaml` and
decision records, why notes, at `.ai/sdlc/why/<id>.md`. Both are written in
a YAML subset that `yamlish.py` parses with the standard library: block
mappings and sequences, sequences of mappings, flow sequences of scalars,
plain and quoted scalars, ints, booleans, null and comments. Anchors,
aliases, tags, block scalars, flow mappings, a second document, duplicate
keys and tabs in indentation are errors naming their line. Dates and
versions stay strings.

```yaml
version: 1                          # required, must be 1
domains:                            # each needs a brief, a why, or both
  - name: billing                   # unique
    paths: ["src/billing/**"]       # globs, at least one
    brief: docs/briefs/billing.md   # must exist
    why: [money-in-cents]           # each id must have a note
protected:
  - path: "db/migrations/**"
    why: frozen-migrations          # optional
preflight:
  - name: Generated client current
    run: npm run codegen:check
pr_sections:
  - heading: Rollout notes
    guidance: Who must act after merge   # optional
system_diff:                        # optional, and so is each list
  contracts: ["api/openapi.yaml"]   # globs; [] turns the list off
  migrations: ["db/migrations/**"]
auto_merge:                         # optional, and so is each field
  ceiling: composes                 # composes or extends; default composes
  max_files: 10                     # positive integer; default 10
  max_lines: 400                    # positive integer; default 400
  blocked_types: [feat]             # Conventional Commit types; [] allows all
  never:                            # extra never-merge globs
    - path: ".github/**"
      why: keep-ci-manual           # optional; must have a note
  watch: Deploys to staging on merge  # optional free text
  block_breaking: true              # refuse `fix!:` titles; default true
  block_binary: true                # refuse binary file changes; default false
  test_files: ["**/*.e2e.*"]        # extra test-file globs; default []
```

A why note's id is its file name without `.md`: lowercase letters, digits
and hyphens. Its front matter holds `title`, `status` (`accepted` or
`superseded`), `decided` (`YYYY-MM-DD`), `paths` (globs), `reopen-when`, and
`superseded-by`, which a superseded note needs. Its body must not be empty.
An unknown key at any level of the overlay is a warning and is ignored,
unless it is a near-miss of an allowed key at that level: ignoring case,
Damerau-Levenshtein distance at most 2 and under half the known key's
length, which also catches case-only variants. A near-miss is an error
naming that key. An unknown key in a why note's front matter is an error.

Globs match repo-relative paths from the root: `**` is any number of whole
segments, `*` and `?` stay within one segment, a pattern ending in `/`
covers its directory, and every other character, brackets included,
matches itself.

### `overlay match`

Takes paths as arguments, and with `--diff <ref>` adds every path from
`git diff <ref>...HEAD`, the staged and unstaged changes, and the untracked
files. A why note applies when it is `accepted` and matches through its own
`paths`, a matching domain's `why`, or a matching protected entry's `why`;
its `via` lists each reason. A `generated` entry lists the paths its glob
matched in `matched`, beside its `pattern` and `regenerate`.
`preflight`, `prSections`, `hooks` and `autoMerge` apply
whatever the paths: `preflight` and `prSections` are the overlay's full lists,
`hooks` holds `guard` and `context`, `false` when unset, and `autoMerge`
is the auto-merge policy resolved with its defaults plus
`declared` saying whether the overlay set `auto_merge`. A call with no path
and no `--diff` reads them with an empty `paths` and no briefs, notes or
protected entries. Without an overlay the lists are empty, `autoMerge` holds
the defaults with `declared: false`, and the notes still match. A problem in
the overlay or a note never fails the
command: errors go in `errors`, unknown overlay keys go in `warnings`, and
the valid parts still match. A skill stops on a non-empty `errors` and asks
the human to run `inspect`; `run-preflight` prints `warnings` and
continues.

### `system-diff`

Takes the same paths as `overlay match`. With `--committed` beside
`--diff <ref>`, it reads only the paths `git diff <ref>...HEAD` names, so
staged, unstaged and untracked files stay out; `pr-checks` uses it after a
fix push. The Feature Map is the directory
the `Feature map` bindings row names, else `features/` beside the skill the
`Verification skill` row names. A row that holds several backticked
tokens names the first one that is a directory in the repo. Each `*.md` file under it is a feature,
named by its first `# ` heading, and `README.md` is the index. A feature
claims a changed path when it names, in backticks, that path, a directory
above it or a glob that matches it. The path need not exist, so a deleted
file still maps. A fenced code block is not read, for the name or for a
claim. A map that is absent, outside the repository or behind a
symlink gives `featureMap.present: false` with a `reason`, never an error.
A symlinked file or directory inside the map is not read and is listed in
`errors`.

`contracts` and `migrations` each take their globs from the overlay's
`system_diff` key, and from `DEFAULT_PATTERNS` in `system_diff.py` when the
overlay leaves that list out. `source` says which. A default list matches
by file name, so it is a guess: a repo whose stack it misses declares its
own. The command reads no diff hunk.

### `inspect`

Runs every check and prints `ok`, the plugin version, the findings and the
assets. The bindings check makes a missing section, or an absent or
`unknown` `Default branch`, `Branching model`, `Code host`,
`Issue tracker` or `Verification` row, an error, and any other row of
setup's template absent or `unknown` a warning. An `Auto-merge` row whose
value is not `off`, `on` or blank, ignoring letter case, is an error; an
absent or blank row means `off` with no warning. A `PR state on open`,
`In review move`, `Orchestrator branch` or `Base sync` row whose value is
outside its list is an error too; absent, blank or `unknown` is fine.
Every overlay, why-note and link problem is an error, except an unknown
overlay key that is not a near-miss, which is a warning. The assets check reads `.ai/sdlc/installed.json`:
a recorded file that is missing, modified or recorded by an older plugin
version is a warning, and so is a known installed workflow that exists but
is not recorded. An error exits 3; warnings exit 0 unless `--strict` is
passed.

### `install-record`

A setup skill runs it after copying files into a repo. It writes each
file's plugin version and SHA-256 to `.ai/sdlc/installed.json`, replacing
that file's entry and keeping the others:

```json
{"version": 1, "assets": {".github/workflows/automated-code-review.yml": {"plugin": "apptension-sdlc", "version": "0.26.0", "sha256": "<hex>"}}}
```

A path that is not a file, or lies outside the repo, exits 2 and writes
nothing. A malformed existing file exits 1.

### `pr auto-merge check`

Read-only policy gate that decides whether a pull request qualifies for
auto-merge. It reads either a GitHub pull request (`<pr>`) through `gh` or a
local branch diff (`--base <ref>`, `--title <text>`, `--body-file <path>`)
through `git`, and prints `verdict` (`qualifies` or `refused`), `reasons`,
`tier`, `size` (`files`, `lines`), `head` and the resolved `policy`. It exits
0 on `qualifies`, 3 on `refused`, 1 on a `gh` or `git` failure, and 2 on a
wrong call (including an unreadable `--body-file`). Unreadable or untraversable
policy paths (`.ai/sdlc`, overlay, why notes, `.ai/sdlc/installed.json`, and
the bindings files unless `--policy-only` is passed), missing tier or title
metadata, too-large (HTTP 406) or file-count-mismatched GitHub diffs, and
unknown file modes refuse with exit 3; only a path that truly does not exist
counts as absent, and callers treat every non-zero exit as refused.

Pass `--policy-only` when a repo merges through its own tooling, keeps the
`Auto-merge` binding `off` or absent so `pr-checks` does not undraft or arm
pull requests, and still wants rules 2 to 7 evaluated against the overlay and
built-in safety rules. With `--policy-only`, rule 1 (the `Auto-merge` binding) is skipped and
unreadable, broken-symlink, or wrong-type `CLAUDE.md` and `AGENTS.md` files do
not refuse; rules 2 to 7, the JSON output, and the exit codes stay unchanged. Without `--policy-only`, rule 1
stays required, and `pr-checks` calls the command without the flag.

Every rule must pass (except rule 1 with `--policy-only`): the `Auto-merge`
binding is `on`; the overlay and why
notes have no errors; the pull request body's `Merge danger & rollback`
section states a single tier within `auto_merge.ceiling` (`One-way door` never
qualifies, and a `Tier:` line naming another tier anywhere after the tier token
refuses); the title starts with a Conventional Commit type not in
`blocked_types` and carries no breaking-change `!` before the colon, such as `fix!:`, unless
`block_breaking` is `false`; file and line counts stay within `max_files` and `max_lines`;
no changed path matches the built-in never list, overlay `protected`, overlay
`auto_merge.never`, contracts or migrations, or a why note's `paths` alongside
a change to that note; and the diff deletes no test file, adds no skip or only
marker in a test file (`.skip`, `.only`, `.todo`, `.fails`, `xit(`, `xdescribe(`,
`@pytest.mark.skip`, `@pytest.mark.xfail`, `pytest.xfail(`,
`pytest.importorskip(`, `@unittest.skip`, `<id>.Skip(`, `<id>.SkipNow(`,
`<id>.Skipf(`), changes no snapshot (`**/__snapshots__/**`, `*.snap`),
changes no symlink, submodule or file mode, and, with `block_binary` `true`,
adds, edits or deletes no binary file (a rename that keeps the content passes).

The built-in never list cannot be shortened by an overlay: `.ai/sdlc/**`, root
`CLAUDE.md` and `AGENTS.md`, `VISION.md`, `CONVENTIONS.md`, `REVIEW.md`,
`.github/workflows/**`, `.github/actions/**`, and every path recorded in
`.ai/sdlc/installed.json`. Test-file detection is a guess by file name and
directory (`*.test.*`, `*.spec.*`, `test_*.py`, `*_test.py`, `*_test.go`,
`*Test.java`, `*Tests.java`, `test/`, `tests/`, `__tests__/`), plus the globs
in `auto_merge.test_files`.

### `pr auto-merge ready`

Read-only check of whether GitHub can auto-merge a pull request into a branch
the way `pr-checks` arms it. It takes `<owner/repo>` and `<branch>` and runs
three checks, each `pass`, `fail` or `unknown`:

| Check | Passes when |
|---|---|
| `autoMergeAllowed` | The repository's **Allow auto-merge** setting is on, read through GraphQL |
| `squashMergeAllowed` | The repository's **Allow squash merging** setting is on, read through GraphQL. `pr-checks` arms with `--squash` |
| `requiredCheck` | The branch requires the `Automated Code Review` status check, in an active ruleset or classic branch protection |

GraphQL answers both settings to a token with read access; the REST repository
endpoint answers them only to an admin. A failed read, or a setting that is not
a boolean, is `unknown`, never `pass`. `ready` is `no` when any check fails,
`unknown` when none fails but one is unknown, and `yes` otherwise. Each failing
check carries a `fix` line naming what a repository admin changes. The command
exits 0 whatever the verdict, 1 when `gh` is missing, and 2 on a wrong call.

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
