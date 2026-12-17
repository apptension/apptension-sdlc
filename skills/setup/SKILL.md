---
name: setup
description: Use when the user explicitly asks to set up or adopt the Apptension SDLC in a repo — auditing the repo against the process checklist, recording its bindings in CLAUDE.md, and filing an issue per remaining gap. Trigger on intent like "set up the SDLC here", "adopt apptension-sdlc in this repo", "audit this repo against our process", "run setup", or "re-run setup after the plugin update". Do not invoke on your own because a bindings section is missing — suggest it instead.
disable-model-invocation: true
requires:
  - id: release-age
    label: A minimum release age on dependency installs
    area: foundation
    detect:
      release_age: true
    intent: >-
      Adding or updating a dependency never resolves a package version
      published less than 7 days ago, so no younger version reaches the
      lockfile, and the repo pins a package-manager version new enough to
      enforce that. A malicious release pushed through a hijacked
      maintainer account is then usually caught and pulled before it can
      enter the repo, without pinning versions or giving up updates.
---

# Setting up a repo

Setup runs against the repo the session is in: first right after the
plugin is installed, then again whenever the plugin updates. A human starts
it; no other process invokes it. The repo is often not ours (a client's,
or another team's), and step 0 establishes whether the operator is a
guest.

Every run is idempotent, and re-running after a plugin update is how a repo
picks up what the update added: see [Re-running](#re-running).

The run produces:

- a `### Dev flow bindings` section in the repo's `CLAUDE.md`, or
  `AGENTS.md` when that is its only agent-instruction file;
- under a Jira tracker with a recorded site, a `.mcp.json` Jira server
  entry at the repo root;
- one issue filed per remaining gap;
- a summary of everything, including what setup could not determine;
- an offer to land the files on a pushed branch, with a draft pull request
  on GitHub.

Before any of that, setup offers the agent-readiness audit, which files
issues through its own gate: see [Offer the agent-readiness
audit](#offer-the-agent-readiness-audit).

Nothing setup writes or files lands before the human has seen what setup
proposes and approved it. Every file stays uncommitted until the
run's last question, [Land the run](#land-the-run).

```mermaid
flowchart TD
    A[Human invokes setup] --> A0[Establish who is adopting: whole team, or operator alone]
    A0 --> R{Run the agent-readiness audit?}
    R -- yes --> RA[audit-agent-readiness]
    RA --> B
    R -- no --> B[Detect the repo]
    B --> C[Audit against the checklist]
    C --> D{Repo too divergent?}
    D -- yes --> E[Design conversation, stop]
    D -- no --> F[Draft bindings + issue table]
    F --> G{Human approves?}
    G -- no --> H[Stop, change nothing]
    G -- yes --> I[Write bindings + Jira server entry uncommitted, file issues]
    I --> J[Print summary]
    J --> K{Land the run's files?}
    K -- no --> L[Leave the working tree as it is]
    K -- yes --> M[Branch, commit, push; draft PR on GitHub]
```

## Write for the operator

The operator has not adopted these processes yet, and this run may be
their first contact with them. Every word for setup's own machinery
(*binding*, *entry*, *probe*, *candidate*, `unknown` as a state) is
foreign to them.

- **Gloss every term of art at first use** in a line setup prints or a
  question it asks, in the line itself. Name the thing in the repo's own
  terms, and the internal word second or not at all. Print an entry id
  with what it is.
- **Every question names the answer a reply that picks nothing gets.** The
  operator answers in a chat, where an empty message cannot be sent, so the
  default reads as an answer, as in `(yes / no, default no)`. An operator who
  knows the vocabulary clicks through as fast as without the glosses. A
  gloss lengthens a prompt and never adds a question, an answer or a stop.

The same reader governs what setup writes: the bindings section opens with
a sentence for a cold reader, and a filed issue argues on the repo's own
terms.

## 0. Establish who is adopting this

Ask one question, before reading anything:

```
Who is adopting this flow in this repo?

  team: this repo's whole team works through it; changes to the repo's
        own tooling are theirs to make and theirs to run.
  solo: only I have this tooling; the repo belongs to someone else, and
        I am a guest in it.

The answer decides what setup is allowed to file in this repo's tracker.
On team, every gap setup can file becomes an issue here. On solo, the gaps
that would commit this repo's owner to paying for an AI credential, or to
giving an agent write access here, are listed for you to raise with them
instead of filed on their behalf; everything else about the run is
identical.

(team / solo, default solo, which files less)
```

Ask it, and infer nothing: not from the remote's owner, push access or
anything else. A contractor with full write access to a client repo is
still a guest, and an employee working in a fork of their own team's repo
is not. No answer is `solo`, which files strictly less.

The answer changes one thing: which entries reach step 5's issue table.
On `solo`, an entry carrying `guest_filable: false` is held back and
reported under `Reported, not filed`. Everything else runs the same.

Done when the answer is `team` or `solo`.

## Offer the agent-readiness audit

Ask on every run, right after step 0 and before step 1 reads anything:

```
Audit whether agents can work in this repo safely, before the setup audit?

  It looks for what makes agents fail here: mistakes they keep repeating,
  a fresh checkout that needs setup by hand, two checkouts that collide on
  a port or a database, and instructions that work around a bug instead
  of fixing it. It works in a throwaway copy of the repo, asks before any
  command that could touch shared state such as a database, and files
  nothing until you pick items from its report. When the repo has a test
  suite, the audit runs it three times, once alone and twice side by
  side, so it takes at least that long.

(yes / no, default no)
```

On `yes`, invoke `audit-agent-readiness`, saying it runs under `setup`. When
it ends, continue at step 1. On `no`, continue at step 1. With
`audit-agent-readiness` missing from the session, skip the question and say
in one line that the audit needs the full `apptension-sdlc` plugin.

The audit writes no repo file and adds nothing to [the run's file
list](#the-runs-file-list). Its issues, and the `agent-readiness` label it
creates on GitHub, are the run's only tracker writes before setup's gate:
each issue is filed on the operator's own yes to that issue, on `team` and
`solo` alike. They are reported in the audit's own `Filed:` lines, so step
6's groups stay as they are. Either answer leaves every later step of setup
unchanged.

Done when the answer is `no`, or the audit has ended.

## 1. Detect

Before anything is written, record the commit the run starts on, `git
rev-parse HEAD`, and the paths already changed in the working tree, `git
status --porcelain --untracked-files=all`. The flag lists each file inside
an untracked directory, where the default collapses it to `dir/` and a
file the run later writes there would match nothing. [Land the
run](#land-the-run) checks the base branch against the commit and marks
the changed paths.

Read [references/detect.md](references/detect.md) and resolve every
bindings row from the repo's own configuration. A value that cannot be
detected is `unknown`, never invented.

Done when every row holds a detected value, a carried-over value, or
`unknown`.

## 2. Audit

Read the bundled `checklist.json` beside this `SKILL.md`: the repo
artifacts these processes depend on. When it is absent, stop and say the
audit needs the full `apptension-sdlc` plugin or skill directory installed,
since the checklist cannot be rebuilt from this file. Render each entry's
`intent`, `grants` and `source` verbatim from the file.

Run every entry's `detect` probe with one command. `T` is
`tools/sdlc-tools` beside this `SKILL.md`. When that directory is absent,
stop and say `apptension-sdlc` has to be reinstalled, because the install
is broken. First check the tools the command needs, `uv`, Python and
`git`. On Windows without `bash`, run `check-deps.ps1` in the same
directory with PowerShell instead:

```text
T=<the directory holding this SKILL.md>/tools/sdlc-tools
bash "$T/scripts/check-deps.sh"
```

A non-zero exit stops the audit: show every line it printed, one per
missing tool with its fix. On 0, run the audit from the repository root:

```text
uv run --project "$T" sdlc-tools setup audit --checklist <the directory holding this SKILL.md>/checklist.json .
```

It prints one JSON report, with one item in `entries` per checklist entry.
Each item has the entry's `state` (`present`, `candidate`, `missing`,
`unknown` or `manual`), the `evidence` behind it, and a `reason` when the
state is `unknown` or `manual`. `--help` states the probe each `detect.kind`
runs, and `--schema` the report's fields.

| Exit | Do |
|---|---|
| 0 | Take each entry's state from the report. Never re-run a probe by hand: a state you disagree with is a defect to report, not to override. A `manual` entry ran no probe: run the check its `reason` names, and its result is the entry's state |
| 1 | **Stop.** Report the `error:` line: `git` is not installed |
| 2 | **Stop.** Report its `error:` and `hint:` lines as a defect in this skill's command |

A `gh` that is missing, fails or is not signed in stops nothing: the
`labels` and `board` entries come back `unknown`, with `gh`'s error as the
`reason`.

A state is what the probe found, not whether the entry applies here. An
entry whose precondition does not hold in this repo, such as
`issue-template` and `area-labels` under a Jira tracker, is not applicable
whatever its state: step 3 leaves it out of its count, step 5 offers nothing
for it, and step 6 reports it nowhere.

Read [references/audit.md](references/audit.md) for the entry flags, the
`labels` rules, the `release_age` check, the project verification
discovery and the vision and conventions discovery.

Check whether `apptension-e2e-testing` is loaded in this session by
checking whether its skills (`e2e-setup` among them) appear in the
session's skill listing: `present` when they appear, `absent` when they
do not or when the harness cannot list its skills. Installed but disabled
counts as `absent`. That result picks the gate's E2E wording and approval
item 7's first row; [references/e2e.md](references/e2e.md#install-path-for-this-harness)
holds the per-harness install line. An absent optional plugin never stops
setup and never becomes an issue.

Done when every entry has a state and `apptension-e2e-testing`
availability is checked.

## 3. Escalate, or continue

Stop and hand off to a design conversation when either holds, naming the
one that tripped:

- **No git remote at all.** There is no host, tracker or board to bind.
- **More than half the applicable non-optional entries are `unknown`.**
  The audit learned too little to act on. A `candidate` does not count.
  Count from `entries`, leaving out each entry step 6 rules not applicable:
  the report's `escalation` field counts every entry.

Use a design or brainstorming skill in the session when present; otherwise
start the conversation directly. The escalation is the stop: name the
condition, hand over what the run learned (the values step 1 resolved and
each checklist result, each named as what it is), and say the rest is a
conversation, not an audit.

These continue to step 4:

- A greenfield repo with no CI and no verification commands. Both rows are
  `unknown`, and `verification-workflow` files the gap.
- A non-GitHub host or tracker. The bindings record the deviation, the
  backlog prints, and nothing is filed.

Done when the run has escalated and stopped, or continues.

## 4. Compose the bindings

Compose the section; the gate releases it to disk. Writing here skips the
gate.

The target is `CLAUDE.md`, created if absent, or `AGENTS.md` when the repo
has that file and no `CLAUDE.md`.

| Existing section | Compose |
|---|---|
| None | Every reserved row, from the template in [references/bindings.md](references/bindings.md). A row the audit could not resolve gets the literal `unknown`, never omitted and never guessed: an absent row reads as "not needed" |
| Present | Update in place. Rows the audit resolved take the new value. Rows it could not resolve keep their value: downgrading a human-written value to `unknown` is a regression. A reserved row the section lacks is added, filled from the audit or `unknown`, which is how a repo bound by an earlier version catches up |

Under a Jira tracker, compose `.mcp.json` and the `.claude/settings.json`
approval key per [references/jira.md](references/jira.md#the-server-entry).

Done when the section is composed, and the server entry too where Jira
calls for one.

## 5. File one issue per gap

An entry is eligible for an issue when it applies in this repo, is
`missing`, carries neither `writes:` nor `optional:`, and on `solo` is not
`guest_filable: false`. An entry that does not apply, by step 2's rule, gets
no issue, no candidate question, no installer question and no backlog line.
Every other applicable entry is reported in step 6.

1. **Dedup and draft.** List open `repo-setup` issues and draft each
   eligible entry's body, per [references/issues.md](references/issues.md).
2. **Candidates.** Ask one question per candidate, per
   [audit.md](references/audit.md#candidates).
3. **Installers.** Ask the installer questions, per
   [references/installers.md](references/installers.md).
4. **The gate.** Read [references/gate.md](references/gate.md). Print the
   bindings, ask the rows it lists, then print the approve prompt. A
   non-GitHub tracker gets the bindings-only prompt and the backlog.

Nothing is written to the repo (no file, no label) and nothing is filed
before the human answers the approve prompt. Everything before it reads.

Every write the gate releases stops at the working tree: no `git add`, no
commit, no branch, no push. Landing is a separate question at
[Land the run](#land-the-run), asked once the run's last file is written:
the installers the gate releases have not written their files yet, and the
landing prompt names every file it commits.

On `yes`, run these approval items in order, and nothing else. Add every
path an item writes to [the run's file list](#the-runs-file-list).

1. Write the composed `### Dev flow bindings` section to its target file,
   uncommitted. This runs on every path, the deviation path included.
2. Only when step 4 composed a `.mcp.json`, write it to the repository root
   and write `enabledMcpjsonServers` into `.claude/settings.json`, both
   uncommitted. Step 4 composes none when the tracker is not Jira, the site
   is `unknown`, or an existing `.mcp.json` does not parse. A file present
   in the third case stays untouched, and the summary's `Written` group
   says so. This runs on `team` and `solo`: it commits nobody to a paid
   credential and grants no write scope.
3. Only under GitHub Issues, ensure the dedup label, once: invoke
   `manage-github-issue`'s `Ensure a label` on this repo, with name
   `repo-setup` and description `Repository setup gap`.
4. Only under GitHub Issues, run `gh issue create` for each approved row,
   in table order. When item 3's outcome is `absent` or `unknown`, file
   none of them: the lookup for the `project-verification-skill` issue
   filters on `repo-setup`, so an unlabeled issue would be filed again on
   the next run. Report each row under `Reported, not filed`, with the
   label's error.
5. Run each queued installer in the order asked: `code-review-setup`, then
   `install-task-template`, then Configure in
   [references/release-age.md](references/release-age.md#configure), then
   `draft-vision-and-conventions`, which also sets its binding rows per
   [references/installers.md](references/installers.md#draft-vision-and-conventions).
   `install-task-template` is reached only under GitHub Issues. Each
   installer's own gate approves its writes.
6. When verification maintenance was approved, invoke
   `setup-verification-maintenance` with the approved configuration and
   rendered files. Reuse that approval when the files match; a changed
   proposal returns to the gate. Leave the install uncommitted.
7. When the E2E question was answered yes, set up E2E: read
   [references/e2e.md](references/e2e.md).
8. When the hooks question was answered yes, turn the guardrail hooks on,
   per [references/hooks.md](references/hooks.md#approval-item-8).

Approval items 3 and 4 make no call against another tracker. Approval
items 5, 6, 7 and 8 write repo files under any tracker.

On `no`, nothing happens, and the run goes to step 6.

Done when the human has answered the approve prompt and, on `yes`, every
approval item that applies has run.

## 6. Summarise

Decide applicability before grouping. An entry whose precondition does not
hold in this repo is not applicable, and is reported nowhere. A probe
cannot express a precondition, so the skill declaring the entry states it,
and this step follows that skill. An entry declaring none applies
everywhere. Reporting a gap the repo's own answers rule out teaches the
operator to stop reading.

Report seven groups. Together they hold every applicable entry and every
bindings row, each in exactly one group:

| Group | What it holds |
|---|---|
| Present | Entries the audit found, plus candidates the human confirmed |
| Written | The bindings rows written, and to which file, plus the `.mcp.json` server entry, the site it points at, and the `.claude/settings.json` approval key where a Jira tracker released them. Then every path in [the run's file list](#the-runs-file-list), one per line, each machine-local path marked as staying on this machine. When approval item 8 wrote the overlay, its line carries the note [hooks.md](references/hooks.md#approval-item-8) gives |
| Filed | Issues created, with their numbers |
| Reported, not filed | Gaps that produced no issue: `optional:` entries found missing, entries `solo` held back, rows the human dropped or declined, and approved rows a missing `repo-setup` label kept from filing |
| `unknown` | Entries whose probe did not run, and why, and separately the bindings rows step 1 could not resolve |
| Skipped as duplicate | Ids already open under `repo-setup`, with numbers |
| Candidates | Each one, and how the human resolved it |

The `e2e-scaffold` entry goes into no group: the summary's E2E line
reports it.

An `unknown` that never surfaces looks like a pass, and an unreported
`optional:` gap or `solo` hold-back is one the repo never hears about.

Before printing, run the orchestrator the gate released, when the `Task
orchestrator` row names one: read
[references/orchestrator.md](references/orchestrator.md).

Print the summary per [references/summary.md](references/summary.md). Then
[land the run](#land-the-run).

Done when the summary is printed and the landing offer is resolved.

### Land the run

After the summary, offer to land the run's files on a branch with a draft
pull request. The offer is the run's last question.

The files are often the run's largest change, so they get a question of
their own. An orchestrator that commits at turn end also reaches
uncommitted files before the operator does, under a message that says
nothing. The prompt names the branch, the message and every file before
anything moves, and a `no` leaves the working tree and the remote exactly
as they are.

#### The run's file list

The list holds every path this run wrote, added as each write happens:

| Writer | Paths |
|---|---|
| Approval items 1 and 7 | The bindings file, `CLAUDE.md` or `AGENTS.md` |
| Approval item 2 | `.mcp.json` and `.claude/settings.json` |
| Approval items 5 and 6 | Each path `code-review-setup`, `install-task-template`, release-age Configure, `draft-vision-and-conventions` and `setup-verification-maintenance` report writing |
| Approval item 7 | Each path `e2e-setup` and `discover` report writing |
| Approval item 8 | `.ai/sdlc/overlay.yaml` and `.claude/settings.json` |
| The orchestrator | Each file `cezar-setup` reports writing |

An installer's report is the source for its paths. A writer that left a
file unchanged, such as an installer that found its files current, adds
nothing.

A listed path that is a symlink (`test -L <path>`) is replaced by the file
it resolves to, relative to the repo root: the write lands in the target,
and git tracks the link, so committing the link stages nothing. A
`CLAUDE.md` linked to `AGENTS.md` lists `AGENTS.md`. A target outside the
repo is machine-local.

Split the list with `git check-ignore -q <path>`. An ignored path is
machine-local: the summary marks it as staying on this machine and the
offer leaves it out. `.ai/cezar/config.json` is the usual one.

#### When to offer

Offer when the list holds at least one path that is not machine-local. The
base branch resolves from `Branching model` by the rule `implement-issue`
uses for its workspace: a row naming a branch gives that branch, and an
absent row gives `Default branch`.

| Condition | Do |
|---|---|
| Nothing to land: the list is empty, or every path is machine-local | Print nothing more. A re-run that changed nothing ends at the summary |
| `Branching model` is `unknown` or names no branch, or the row is absent and `Default branch` is `unknown` | Skip the offer and say: "No base branch resolves from the bindings, so there is nothing to land on. The files above stay uncommitted." Name the row that blocked it: `Branching model`, or `Default branch` when `Branching model` is absent |
| No `origin` remote | Skip the offer and say: "This repo has no `origin` remote, so the files above stay uncommitted." |
| Otherwise | Print the prompt |

#### The prompt

```
Land what this run wrote on a branch with a draft pull request?

  branch  chore/repo-setup, cut from origin/main
  commit  chore: record dev flow bindings and add a task issue form
  files   CLAUDE.md
          .github/ISSUE_TEMPLATE/task.yml
  then    push to origin and open a draft pull request that links #42

Only these files go into the commit. Anything else in your working tree
stays as it is. .ai/cezar/config.json stays on this machine: git ignores it.

(yes / no, default no)
```

- **files**: every path, one per line, `.mcp.json` included where one was
  written. A teammate's Jira works only once `.mcp.json` lands, so it is
  never folded into a count. A path step 1 found already changed is
  marked, because the commit takes the whole file and the prompt shows
  names, not contents. A tracked file reads `(holds your changes from
  before this run; they are committed too, see git diff <run-start> --
  <path>)`. A file step 1 saw untracked reads `(was untracked before this
  run; all of it is committed, open the file to review it)`, since git
  holds no earlier copy to diff against.
- **branch**: `chore/repo-setup`. When that name exists, locally
  (`git rev-parse --verify --quiet refs/heads/chore/repo-setup`) or on
  `origin` (`git ls-remote --exit-code --heads origin chore/repo-setup`),
  `chore/repo-setup-<YYYY-MM-DD>`.
- **commit**: one subject in the `Commit convention` row's style, naming
  what landed: `chore: record dev flow bindings` plus a clause for what
  the installers added. A row that is `unknown` gets a plain imperative
  subject in sentence case.
- **then**: the issues the run filed, by number. A run that filed none
  drops the "that links" clause. When the `Code host` row is not GitHub,
  the line reads `push to origin; the pull request is yours to open`.

The default is `no` here, where the gate's default is `yes`. This answer pushes
to a shared remote and opens a pull request others see, so the answer an
operator reaches by not deciding is the one that changes nothing.

On `no`, nothing changes and nothing more prints. The `Written` group has
already listed every file. On `yes`, read
[references/land-the-run.md](references/land-the-run.md) and follow it.

Done when the operator has answered `no`, the reference's last step has
run, or the offer was skipped with its line.

## Re-running

A re-run runs every step as a first run does. It audits against the
installed `checklist.json` and composes against the installed reserved
rows, so whatever the SDLC added since the last run surfaces as a gap:

| Since the last run | The re-run |
|---|---|
| Nothing changed | Reports everything present, writes nothing, files nothing, offers nothing to land |
| The SDLC reserved a new bindings row | Adds the row, from the audit or `unknown`, and keeps every existing value (step 4) |
| The SDLC added a checklist entry the repo lacks | Files one issue for it, or offers its installer (step 5) |
| An earlier run filed the gap | Skips it: dedup keys on the `repo-setup` marker (step 5) |
| The orchestrator configuration drifted from the bindings | Reconfigures it and reports which values moved ([orchestrator.md](references/orchestrator.md)) |
| One of the gate's five rows is still `unknown` | Asks it again at the gate |
| No suite bound in `### E2E bindings` | Asks the E2E question again, defaulting to no after a `not adopted` |
| The guardrail hooks are not both on | Asks the hooks question again ([hooks.md](references/hooks.md)) |

The landing offer then covers exactly what the re-run wrote. A re-run after
a partial first run is how to resume one.

Moving a bound repo onto Jira takes a hand edit to `Issue tracker` first,
then the re-run: see [references/jira.md](references/jira.md#moving-a-bound-repo-onto-jira).
