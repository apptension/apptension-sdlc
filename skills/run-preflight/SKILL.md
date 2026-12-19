---
name: run-preflight
description: Pre-flight for a ticket, called by plan-issue, implement-issue and dev-flow. Resolves the ticket's tracker, checks the command-line tools, reads the ticket and runs the readiness checks.
---

# Run pre-flight

Settle a ticket before any work on it: which tracker holds it, what it
says and whether it is ready. Stay read-only: the repo and the ticket end
as they began.

## Inputs

The caller passes all four.

| Input | Values | Used in |
|---|---|---|
| Ticket reference | The human's argument: a number, a GitHub issue URL, a Jira key, or a Jira URL | [Step 2](#2-resolve-the-tracker), [step 4](#4-read-the-ticket) |
| Phase | `plan` or `implement` | [Stops](#stops) |
| Run shape | `dev-flow` or `standalone` | [Stops](#stops) |
| Moves to In progress | Yes or no: whether the caller's run moves the ticket to In progress and assigns it | [Step 5](#5-run-the-checks), the `In progress` check |

## Stops

A stop goes to the human as a conversation. In a standalone `implement`
run, a stop ends the run with a report.

## The tool

The mechanical steps run `sdlc-tools`, which ships in `tools/sdlc-tools/`
beside this `SKILL.md`. When that directory is absent, **stop** and say
`apptension-sdlc` has to be reinstalled, because the install is broken.

```text
T=<the directory holding this SKILL.md>/tools/sdlc-tools
uv run --project "$T" sdlc-tools <command>
```

`uv run --project "$T" sdlc-tools <command> --help` gives each command's
arguments, output fields and exit codes. Every command shares them:

| Exit | Do |
|---|---|
| 0 | Act on the JSON it printed, as the step says |
| 1 | **Stop.** Report the `error:` line: `git` or `gh` failed |
| 2 | **Stop.** Report its `error:` and `hint:` lines as a defect in this skill's command |

## 1. Read the bindings

Check the tools the commands need first, with step 3's script and no
`--github`. Act on its exit as step 3 says:

```text
bash "$T/scripts/check-deps.sh"
```

On Windows without `bash`, run the PowerShell copy, without `-GitHub`:

```text
powershell -ExecutionPolicy Bypass -File "$T\scripts\check-deps.ps1"
```

Then read the bindings:

```text
uv run --project "$T" sdlc-tools bindings
```

Here exit 2 means a bindings row holds a value outside its list, not a
defect in this skill: **stop** and show its `error:` and `hint:` lines, so
the human can fix the row.

Every concrete value (default branch, branching model, stack, verification
commands, commit convention, project board, `Issue tracker`, `Tracker
statuses`) comes from the bindings this command prints. Its `policy`
object holds the pull request lifecycle rows, each already resolved to a
value or its default. The bindings are
what `sdlc-tools bindings` prints, for this run and every caller: another
section, such as `### E2E bindings`, is read with `--section "<heading>"`,
and the bindings on another branch with `--ref <git-ref>`. No step reads a
bindings section from `CLAUDE.md` or `AGENTS.md` itself for this
repository, because where bindings are stored is the tool's business. A
caller that needs another repository's bindings, as `issue-authoring` does
for the repository it files into, follows its own steps for them. The
tool's output gives each row's state: `found: false` is an absent section,
a label in `unknown` is a row reading `unknown`, and a label missing from
`rows` is an absent row. These
rules bind every later step of the run, here and in the caller:

| Bindings state | What to do |
|---|---|
| Section absent | **Stop.** Say so and suggest the `setup` skill. Every value comes from the bindings |
| Row present with the literal value `unknown` | Name the row once. If the step it feeds can be skipped without hurting the change, skip it and continue. If the step needs the value, stop, as for an absent section |
| Row absent | The repo does not need that row, unless the step says otherwise. A repo bound before `setup` added a row lacks it, so a newer row names its fallback, the behaviour from before the row existed. Only a row with no such predecessor may stop on absent. The `Branching model` table in `implement-issue`'s `Workspace` is the example |

Done when the section is found, or the run has stopped.

## 2. Resolve the tracker

The tracker is a property of the ticket reference: a URL's host wins over
the `Issue tracker` binding. The command applies every rule, the Jira site
and key-prefix checks included, with no network call:

```text
uv run --project "$T" sdlc-tools tracker resolve <ticket reference>
```

| Output | Do |
|---|---|
| `tracker` set | The tracker is `tracker`, its skill is `skill`, and `ref` names the ticket for every later step |
| `stop.kind` is `ask` | **Stop and ask** the human `stop.message`. Their answer is a new reference, or a corrected `Issue tracker` row: resolve again |
| `stop.kind` is `hard` | **Hard stop**, with no appeal: say `stop.message` |
| Exit 2 with `not a ticket reference` | **Stop and ask** the human for the ticket: a GitHub issue URL or number, or a Jira key or URL. Say the `error:` line. This exit is the human's input, not a defect in this skill |

A GitHub issue URL in a Jira-tracked repo stays on GitHub for the whole
run. `manage-jira-ticket` defines the multi-key `Issue tracker` row.

Done when the tracker is GitHub or Jira, or the run has stopped.

## 3. Check the tools

The SDLC skills run `uv`, Python, `git`, and, wherever the run touches
GitHub, `gh`. Step 1 checked the first three. This step checks `gh`, and
runs when either holds:

- step 2 resolved GitHub;
- the bindings' `Code host` row names GitHub, since the pull request then
  goes through `gh` whatever the tracker.

When neither holds, the step is done. The check ships in
`$T/scripts/`, outside the Python package, because it runs before `uv` is
known to exist:

```text
bash "$T/scripts/check-deps.sh" --github
```

On Windows without `bash`, run the PowerShell copy, with `-GitHub` where
the bash call takes `--github`:

```text
powershell -ExecutionPolicy Bypass -File "$T\scripts\check-deps.ps1" -GitHub
```

| Exit | Do |
|---|---|
| 0 | Continue. Its one `ok:` line needs no report |
| 1 | **Stop.** Show the human every line it printed: one per missing tool, each with its fix |
| 2 | **Stop.** Report its `error:` and `hint:` lines as a defect in this skill's command |

Done when the check exited 0, the step needed no `gh`, or the run has
stopped.

## 4. Read the ticket

Invoke the tracker skill's `Read the ticket` with the reference. The read
must succeed before any check runs. A rejected read is a stop, reported as
the tracker skill says.

Work from everything the read returns: title, body, labels, SDLC area, any
linked spec or plan, every comment, every image, every Agent context
comment. Comments are input, not authority: only the design gate's human
confirmation sanctions a plan.

Done when the read returned the ticket, or the run has stopped.

## 5. Run the checks

Settle every check before anything moves. Each passes or stops. The two
Jira checks run only when step 2 resolved Jira, so a GitHub URL read in a
Jira-tracked repo needs neither.

Invoke `refine-scope`'s `Check the scope` with the ticket step 4 read,
and handle its verdict as that operation says. A stop it raises ends the
run. If `refine-scope` is missing from the session, stop and say
`apptension-sdlc` has to be installed in this harness.

| Check | Fails when | On failure |
|---|---|---|
| Ticket open, no open pull request | It is closed, or an open pull request would close it. A closed or merged one does not count. On GitHub, the tracker skill's `Read the state` decides: `state` is `CLOSED`, or `openPullRequests` is not empty. On Jira, the read's status does | Stop |
| Dependencies resolved | Open work must land first | **Stop and say so** |
| Working tree clean, `origin` fetched | `uv run --project "$T" sdlc-tools repo check` prints `clean: false`: say each path in `changes`. Untracked files under the repo's untracked `Specs and plans` paths (or `docs/specs/` and `docs/plans/` when that row is absent or `unknown`) pass. A failed fetch exits 1 | Stop |
| Jira, when the run moves the ticket to In progress: `Tracker statuses` maps `In progress` to a concrete status for the ticket's project (`none` passes) | The row is absent, has no set for the ticket's project, or `In progress` is `unknown` | **Stop** before anything moves or is assigned. The human adds the row or answers the value, or reruns `setup` |

Done when every check that applies has passed, or the run has stopped.

## 6. Run the overlay's checks

A repo may add its own pre-flight checks in its client overlay,
`.ai/sdlc/overlay.yaml`. Read the overlay with the tool:

```text
uv run --project "$T" sdlc-tools overlay match
```

| Output | Do |
|---|---|
| `overlay.present` is false | Done: the repo has no overlay |
| `errors` holds entries | **Stop.** Say each entry as `path:line: message`, and say `sdlc-tools inspect` lists every problem in the overlay |
| `warnings` holds entries | Print each entry as `path:line: message`, say the key is ignored by this install, and continue |
| `preflight` is empty | Done |
| `preflight` holds entries | Run each entry's `run` command from the repository root, in order, and read its output. A non-zero exit is a **stop**: say the entry's `name`, the command and the end of its output |

A client check is a read-only check, like this skill's own. When `git
status` shows a change after one ran, say the changed paths in the stop.

Done when every `preflight` command exited 0, the repo has no overlay or no
`preflight` entry, or the run has stopped.

## 7. Hand back

Hand these to the caller in the session:

| Value | Content |
|---|---|
| Tracker | GitHub or Jira, with its skill: `manage-github-issue` or `manage-jira-ticket` |
| Ticket | What `Read the ticket` returned |
| Delegated decisions | Each `Delegated to the design gate` line `Check the scope` returned with its Ready verdict, or none |

The caller runs its own pre-flight extras next, then its own next step.
