# Detect

Read at step 1. Resolve every row from the repo's own configuration.

## Sources

| Value | Source |
|---|---|
| Code host | `git remote -v` |
| Issue tracker | See [Issue tracker](#issue-tracker) below |
| Default branch | `git symbolic-ref refs/remotes/origin/HEAD` |
| Branching model | The base branch of the last ~30 merged pull requests (`gh pr list --state merged --limit 30 --json baseRefName`), read as where feature work lands. A clear majority onto the default branch is GitHub flow. A clear majority onto another branch names that branch as the one feature work integrates through, whatever the repo calls the model. No merged pull requests, no clear majority, or a host this cannot query on leaves the row `unknown`. Read merge history only: a branch on the remote, such as `origin/develop`, says nothing about whether anything merges into it |
| CI provider | `.github/workflows/`, `bitbucket-pipelines.yml`, `.gitlab-ci.yml`. None of them found leaves the row `unknown`, never `none`: a provider this list omits, such as CircleCI, looks the same. An existing row reading `none` is carried over only while none of them is found: a detected provider replaces `none`, and the gate names the change, since `pr-checks` reads `none` as "a head with no checks is green" |
| Stack | The manifests, read for what the repo is: `package.json` (plus its lockfile, `engines`, and framework dependencies), `pyproject.toml` or `requirements.txt`, `go.mod`, `Cargo.toml`, `composer.json`, `Gemfile`, `pom.xml` or `build.gradle`, plus `Dockerfile` and any pinned-version file (`.nvmrc`, `.python-version`, `.tool-versions`). Record the language and its runtime version, the package manager, and the dominant framework, in the repo's own names. A polyglot repo names each part |
| Verification commands | `package.json` scripts, `Makefile` targets, `pyproject.toml`, `composer.json`, plus the E2E command under [Verification and E2E](#verification-and-e2e) |
| Verification skill | Optional repository-relative `SKILL.md` path from the project verification discovery in [audit.md](audit.md#project-verification-discovery). Preserve a valid explicit binding. An absent row keeps the command-only flow until a project skill is found or created |
| Automated reviewer | The GitHub Actions repository variable `AUTOMATED_REVIEWER`, after a confirmed automated-review workflow. It is exactly `claude` or `codex`. An empty or unsupported value is a configuration failure, not an `unknown` binding. Also confirm no second independently triggered automated-review workflow is active: two active reviewers are the same misconfiguration |
| Automated review blocks merge | Read from the integration branch's rules on the code host, with or without a reviewer; see [Automated review blocks merge](#automated-review-blocks-merge) |
| Manual review trigger | Optional. An existing `### Dev flow bindings` row, carried over verbatim while `Automated reviewer` stays `unknown`. A detected `claude` or `codex` reviewer drops the row, and the gate names the drop: `pr-checks` reads the row as "no round arrives on its own", which an automatic reviewer makes false. Otherwise the row is absent, unless the gate's question names a comment. Configuration cannot show a reviewer that runs on request, such as a GitHub App answering a `@<bot> review` comment, so only a human records it |
| Review comment | Optional. An existing `### Dev flow bindings` row, carried over verbatim whatever `Automated reviewer` reads. Otherwise absent: no configuration shows a review comment's shape, so only a human records it |
| Code review skill | Optional. An existing `### Dev flow bindings` row naming a skill, carried over verbatim. Otherwise absent: no configuration shows which review skill a team wants, so only a human records it. An absent row runs `review-change` for the pre-PR review |
| Auto-merge | Optional. An existing `### Dev flow bindings` row with a value, carried over verbatim, and nothing else: setup never changes it. With no row, or a blank one, and `Code host` GitHub, the gate asks. With any other code host the row stays absent, because arming runs `gh pr merge --auto`. See [Auto-merge readiness](#auto-merge-readiness) |
| Commit convention | The Conventional Commits prefix rate across the last ~50 subject lines |
| Specs and plans | An existing `### Dev flow bindings` section's own value, and nothing else. With no such section, `unknown`. A planning directory on disk (such as `docs/specs/` or `docs/plans/`) says nothing about whether the repo ignores it, and a row naming a tracked path turns working notes into committed content. The paths and their ignore rule are a human's call |
| Board | Human-supplied. Carry over an existing row that already names a board view. A carried-over row naming a project and no view is resolved at the gate like a fresh one. Otherwise `unknown` until a human names the GitHub Project, however many the `board` probe returned: the probe proves the owner has a project, and ties none of them to this repo. Under a Jira tracker the row is absent, and that is correct: Jira status transitions carry the card |
| Task orchestrator | An existing `### Dev flow bindings` row, carried over verbatim, and nothing else. With no row, `unknown`, and the gate asks. `unknown` means this repo works its issues in live sessions, the ordinary case. See [Task orchestrator](#task-orchestrator) |
| E2E | See [Verification and E2E](#verification-and-e2e) |
| Product vision | The vision and conventions discovery in [audit.md](audit.md#vision-and-conventions-discovery): an existing row, else a candidate the human confirms. `unknown` until a file is confirmed or drafted |
| Code conventions | The same discovery. A confirmed `DESIGN.md` alone covers the UI part only, so the row stays `unknown` until a conventions file is confirmed or drafted |

## Issue tracker

Scan the last ~300 commit subjects and ~100 merged pull-request titles for
`[A-Z][A-Z0-9]*-\d+`, and count prefixes with `sort | uniq -c | sort -rn`.

| Evidence | Result |
|---|---|
| A prefix in at least five of them, and the most frequent prefix found | Propose it as the Jira project key. Every other prefix in at least five of them is a candidate second key. All go to the gate with the site question, never written on their own |
| Below that, and no Jira-shaped reference at all | GitHub-tracked. Nothing asks |
| Below that, with at least one Jira-shaped reference | Ambiguous. Propose nothing; the gate asks whether the repo is Jira-tracked |
| An existing `Issue tracker` row already naming Jira | Carry it over as-is and skip the regex |

Five, because a lone noisy prefix with no competitor is the most frequent
by default: three stray `PR-N` references must not make a Jira repo. The
regex also matches `UTF-8`, `ISO-8601`, `SHA-256`, `RFC-2119`, `PR-42` and
`GH-123`. Dominance removes that noise, so use no stoplist. A candidate
second key can still be noise such as `UTF-8`, which is why the gate asks
before any second key is written. A carried row skips the regex: the regex
never overrides a value a human set.

Whenever the effective tracker is Jira (proposed, ambiguous, or carried
with a value missing), the gate asks the Jira questions in
[jira.md](jira.md#gate-questions).

## Automated review blocks merge

The row records whether an open review thread stops a pull request from
merging into the integration branch, the branch `Branching model` names. On
GitHub, read both places a branch can require it:

```bash
gh api repos/<owner>/<repo>/branches/<branch>/protection \
  --jq '.required_conversation_resolution.enabled'
gh api repos/<owner>/<repo>/rules/branches/<branch> \
  --jq '[.[] | select(.type == "pull_request")
         | .parameters.required_review_thread_resolution] | any'
```

`<branch>` goes into both paths URL-encoded, so `release/1.x` is
`release%2F1.x`. The branch-rules endpoint returns only rules a ruleset
actively enforces; a ruleset in `evaluate` or `disabled` mode contributes
none.

| Result | Row |
|---|---|
| Either read prints `true` | `yes` |
| Both reads succeed and neither prints `true`. A protection read that answers 404 `Branch not protected` counts as `false` | `no` |
| A read fails any other way, such as a 404 `Not Found` for a token that cannot see the branch's protection, or the code host is not GitHub | `unknown`, asked at the gate |

The read suggests a value, and the gate shows it with the drafted table.
An existing row whose value differs from the read stays as it is, and the
gate names both, so the human picks.

## Auto-merge readiness

When the `Auto-merge` row reads `on`, carried over or answered at the gate,
read whether GitHub can auto-merge into the integration branch, the branch
`Branching model` names:

```text
uv run --project "$T" sdlc-tools pr auto-merge ready <owner>/<repo> <integration branch>
```

`<owner>/<repo>` is the GitHub repository `Code host` names, read from the
`origin` remote (`git remote get-url origin`).

It reads three checks: the repository allows auto-merge, it allows squash
merging, and the branch requires the `Automated Code Review` status check.
The gate prints the result with one more check of its own: `Automated
review blocks merge` reads `yes`. `pr-checks` arms only when all four hold.
The read writes nothing, and setup never changes a repository setting:
each `fix` line names what a repository admin changes. With the integration
branch `unknown`, skip the read; the gate says so. A non-zero exit reads as
every check `unknown`, with its `error:` line.

## Task orchestrator

The row and this machine's state are two facts, and they stay apart:

- The row is the repo's decision, written into the committed bindings file.
- Whether this machine is configured differs per developer, because the
  orchestrator's configuration is git-ignored and never travels with a
  clone.

Read the row from the bindings or ask for it. An orchestrator binary on
`PATH`, or an orchestrator directory in this checkout, is one developer's
install and never evidence for the row. Step 6 probes the machine, the
only step that acts on it.

## Verification and E2E

**`E2E` row.** Read the `### E2E bindings` section's `Location` row in the
bindings file. A suite is bound when `<Location>` holds a
`playwright.config.{ts,js,mjs,cjs}`. Resolve a bound suite to its spec dir
by the rule `generate` applies, reading that config only. Its `testDir`
resolves from `<Location>`, as Playwright resolves it.

| Found | `E2E` row |
|---|---|
| A bound suite whose `testDir` is at or above `<Location>`, `.` included, is an expression such as `join(__dirname, 'tests')`, or is not named | `<Location>/specs`, where `generate` writes specs: it reads `testDir` only as a string literal |
| A bound suite whose `testDir` resolves outside the repo root | `unknown` as the audit's result, with the config named on the `Could not determine` line. Step 4 keeps the value an existing row holds |
| Any other bound suite | Its resolved `testDir`, repo-relative: `testDir: './tests'` records `<Location>/tests`, and `'../tests'` at `apps/e2e` records `apps/tests` |
| No bound suite, and the row already reads `not adopted` | `not adopted` |
| No bound suite | `unknown` |

No bound suite covers a missing section, a missing `Location` row, and a
`Location` whose config is gone. A `playwright.config.*` elsewhere that
`Location` does not point at is another suite, and earns no credit. The
gate's E2E question settles the row when no suite is bound, per
[gate.md](gate.md#the-e2e-question).

**E2E verification command.** Add one only when a scaffold resolved and at
least one `*.smoke.spec.*` file exists under the `E2E` row's spec dir. A
fresh scaffold with `discover` declined has zero specs, and a smoke run
against none fails falsely.

- The command is `cd <Location's package root> && <detected manager> run
  test:e2e:smoke`, when that script exists. The script lives in the
  suite's own `package.json`, so the `cd` is required. It starts from
  `<Location>`, because the spec dir can sit outside the suite.
- Fall back to `test:e2e` only when `e2e-setup` wrote the scaffold (status
  `ok`). A `conform` scaffold's `package.json` belongs to the repo's
  authors, and its `test:e2e` may be absent or run far more.
- Never the granular suite: `implement-issue`'s `E2E tests` runs an issue's own
  specs.
- With no qualifying script, add no E2E command.

## Unresolved values

A value detection cannot resolve is `unknown`, reported on the gate's
`Could not determine` line. A guessed default branch or verification
command is worse than none, because later processes act on it.

Five rows go to the human at the gate when `unknown`: `Board`, `Stack`
(no manifest recognisable), `Branching model`, `Task orchestrator`, and
`Automated review blocks merge`.
See [gate.md](gate.md#rows-the-gate-asks-about).

`Stack` is what every filed issue is written in terms of, and what a CI
workflow is composed for. A run without it hands the next agent nothing to
compose against.
