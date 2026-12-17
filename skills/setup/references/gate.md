# The human gate

Read at step 5, before anything is written or filed. Print the drafted
bindings first, ask the rows below, then print the approve prompt.
`CLAUDE.md` in every prompt stands for the file step 4 chose, so a repo
whose bindings go to `AGENTS.md` sees `AGENTS.md`. The operator can go and
look at the file named, and a wrong name defeats that.

## Rows the gate asks about

Ask each of `Board`, `Stack`, `Branching model`, `CI provider` and `Task
orchestrator` that step 1 left `unknown`, one line each, before the approve prompt. Every
other `unknown` row goes to the `Could not determine` line. Ask `Manual
review trigger` when `Automated reviewer` is `unknown` and no row carried
over. Ask `Board` also when a carried row names a project and no view:
skip the project question and resolve the view. Ask
`Automated review blocks merge` when step 1 left it `unknown`, or when an
existing row differs from what step 1 read. Ask `Auto-merge` when the
section has no `Auto-merge` row, or a blank one, and `Code host` is GitHub. Under Jira, add the Jira
questions in [jira.md](jira.md#gate-questions).

```
Board: no GitHub Project is tied to this repo. Working an issue through
this flow moves its card across a board view of that project as work starts
and goes up for review, so a project named here is a step that happens on
its own, and one left unknown is a step that is skipped. Name the GitHub
Project, its owner and its number, or answer `unknown`, the default.
Stack: no manifest here was recognisable, so setup does not know what this
repo is built with. Every issue it files is written in those terms (the
commands your CI would run, the manifest it installs from, the runtime it
pins), so left unknown, those issues have to ask you for the stack
instead of proposing something concrete. Name the language, runtime
version, package manager and framework, or answer `unknown`, the
default.
Branching model: setup could not tell where feature work starts in this
repo. Nothing here has been merged yet, or what has went to more than one
branch. Every branch this flow cuts starts from the branch you name here,
and every pull request it opens is based on it, so left unknown the flow
has no start point and stops instead of picking one. Name the model and the
branch feature work starts from and lands on ("GitHub flow, off main" is a
complete answer), or answer `unknown`, the default.
Automated review blocks merge: setup could not read whether an open
review thread stops a pull request from merging into <branch>, or the row
says <row value> and the branch rules say <read value>. With yes and an
automated or comment-triggered reviewer, an implementation fixes small
deferred minors on its changed lines before the pull request opens, so the
reviewer has none of those to file. Larger minors stay in Left undone
either way. With no, or with human review only, every minor stays in Left
undone. (yes / no, default unknown)
CI provider: setup found no CI configuration it knows. If CI runs here
through another provider, name it. If no CI runs on pull requests at all,
answer `none`: the PR-checks loop then counts a pull request with no checks
as green. Answer `unknown`, the default, to leave it unknown.
Task orchestrator: do you want to hand issues off to run unattended? A dispatched
issue is taken to a draft PR without holding your session open, on your own
subscription, on this machine or a server you own. `cezar` is the orchestrator
this SDLC supports; `none` leaves every issue worked in a live session, as now.
(cezar / none, default none)
Auto-merge: should a pull request that passes every check merge on its
own? With on, the PR-checks loop arms GitHub's auto-merge on a pull
request whose CI is green, whose automated review raised nothing blocking,
whose review threads are resolved and which passes the auto-merge policy
check, and takes it out of draft to do so. With off, every pull request
stays in draft and a person merges it, as now. (on / off, default off)
Manual review trigger: no automated review workflow runs here. If a reviewer
reviews a pull request when someone posts a comment, such as `@codex review`,
name that comment and the account its reviews come from. The PR-checks loop
then hands a green pull request to you and asks before it posts the comment
for another round. Answer `none`, the default, if no reviewer works that way.
```

An answer replaces the row's value in the table about to print. No answer
leaves it `unknown`, reported on `Could not determine`. `Manual review
trigger` is the exception: a named comment writes the row, and no answer
leaves the row out. No question stops setup, and none is asked for a row
step 1 resolved. The `Branching model` question warns about a stop in
`implement-issue`'s `Workspace`, a later process.

When step 1 replaced a carried `CI provider` of `none` because it found
CI configuration, print `CI provider: was none, now <provider>. A pull request
with no checks is reported again rather than read as green.` before the
approve prompt.

When step 1 dropped a carried `Manual review trigger` row because it
detected a `claude` or `codex` reviewer, print this line before the approve
prompt, with the row's old value:

```
Manual review trigger: dropped (was <old value>). An automated reviewer now
reviews every push, so the PR-checks loop no longer waits for you to start a
round. Re-add the row by hand if that reviewer still needs a comment.
```

**Task orchestrator is a closed choice.** The other rows ask for facts
with unbounded answers. This one asks a preference with a known answer
set, so it offers the options. A name outside the set is recorded verbatim,
since the row is not Cezar-specific, and the gate says nothing can
configure it yet.

**`Auto-merge` is a closed choice too.** `on` or `off` writes the row,
`| Auto-merge | <answer> |`, right after the `Automated review blocks
merge` row, and no answer writes `off`, so a re-run does not ask again. A
carried-over row with a value is never asked about or changed, whatever it
reads.

When the row reads `on`, carried over or just answered, print the
[readiness read](detect.md#auto-merge-readiness) before the approve
prompt. A row reading `on` with every check passing prints one line:

```
Auto-merge: on. GitHub can auto-merge into <branch>.
```

Otherwise print each check that did not pass, its `fix` line for a
failure, or its `detail` for an `unknown`:

```
Auto-merge: on, but the PR-checks loop will not arm until these pass:
  - Allow auto-merge is off. Turn on Allow auto-merge in the repository's
    Settings → General → Pull Requests (needs a repository admin)
  - Automated review blocks merge reads no. Require conversation
    resolution on <branch>, then rerun setup
```

With the integration branch `unknown`, print `Auto-merge: on, but setup
could not check whether GitHub can auto-merge, because the branching model
is unknown.` The row is written as answered either way: the PR-checks loop
checks the same things before it arms, and a failing check leaves the pull
request in draft for a person to merge.

**`none` is an answer.** Answering `none` writes `none`. It dispatches
nothing, like `unknown`, but `unknown` brings the question back on every
re-run and `none` records a settled decision. `CI provider` has the same
fourth state: `none` is a human's confirmation that no CI runs, which
`unknown` never is. These two rows alone have it.

### The E2E question

Step 1's `E2E` row decides it, whether or not `apptension-e2e-testing` is
in the session:

| Step 1 found | Do |
|---|---|
| A bound suite whose `testDir` resolves outside the repo root | Ask nothing. The `Could not determine` line names its config |
| A bound suite | Print `E2E suite: <spec dir>, from ### E2E bindings` under the bindings table, and ask nothing |
| No bound suite | Ask the question below, beside the Task orchestrator question |

```
E2E tests: no end-to-end test suite is bound to this repo yet. A yes runs
e2e-setup after you approve: it proposes a location and layout from this
repo's own stack and shows them before writing anything. Issues worked
through this flow can then get browser tests written for them.
(yes / no, default yes)
```

Apply every change below whose condition holds:

| Condition | Change to the prompt |
|---|---|
| The row reads `not adopted` | It opens with "This repo answered no last time." and its last line reads `(yes / no, default no)` |
| The row names a spec dir that no bound suite backs, carried from an earlier run | It opens with "The `E2E` row names `<spec dir>`, but `### E2E bindings` binds no suite there, so issue work skips E2E tests. A yes lets e2e-setup find and bind that suite." |
| Step 2 found `apptension-e2e-testing` `absent` | The sentence starting "A yes runs e2e-setup" reads "A yes prints how to install the E2E plugin, and a setup run in a new session then sets the suite up." |

| Answer | Composed `E2E` row | Approve prompt |
|---|---|---|
| yes | `unknown`, until approval item 7 runs | Names the E2E effect |
| no | `not adopted` | Leaves the E2E effect out |

The question returns on every run until a suite is bound, and a
`not adopted` row sets its default to no.

### The hooks question

Ask it, or print that the hooks are on, per
[hooks.md](hooks.md#the-question).

### Resolving the board view

After a `Board` answer names a GitHub Project, or a carried row names one
and no view, resolve the view before the approve prompt. The project is
the human's to name, however many `gh project list` returns.

List its views. Query both roots, since a user-owned project makes
`organization` null and an org-owned one makes `user` null, and read the
non-null `projectV2`:

```bash
gh api graphql -f query='
query($owner:String!, $number:Int!) {
  organization(login:$owner) {
    projectV2(number:$number) {
      title
      views(first: 20) { nodes { name layout number } }
    }
  }
  user(login:$owner) {
    projectV2(number:$number) {
      title
      views(first: 20) { nodes { name layout number } }
    }
  }
}' -F owner=<owner> -F number=<number>
```

Keep only `BOARD_LAYOUT` nodes. A table or roadmap view is not a board.

| `BOARD_LAYOUT` views | Do |
|---|---|
| None | Leave the row `unknown`, and say the project has no board view |
| Exactly one | Write it into the row without asking |
| More than one | Ask, offering the view names |

```
Board view: <project title> has more than one board: <view>, <view>,
and <view>. Which one should this repo use? Cards still move by the
project's Status field; the view is what a reader of the bindings looks
at. Name the view, or answer `unknown`, the default, to leave Board unknown.
```

An answer matching a listed view fills the row. Any other answer, none, or
a failed lookup (wrong number, no access) leaves the whole row `unknown`.
The row always names a view with its project.

## The approve prompt

```
Issues to file (4): nothing is written or filed until you confirm

| # | Title                                                    | Labels                   |
|---|----------------------------------------------------------|--------------------------|
| 1 | [Task]: Add an issue template with acceptance criteria   | repo-setup, issue-intake |
| 2 | [Task]: Label issues by area of work                     | repo-setup, issue-intake |
| 3 | [Task]: Triage newly opened issues automatically         | repo-setup, issue-intake |
| 4 | [Task]: Run the verification suite on every pull request | repo-setup, ci           |

Already filed, skipping: automated-review-workflow (an automated code
  review on every pull request), already open as #31
Could not determine: board, not answered above, so no card gets moved
  until a row names one

Three things happen if you confirm.

This repo's CLAUDE.md gains a "### Dev flow bindings" section: a short
table of this repo's own values (default branch, the commands that verify
a change, the tracker, the board) that these processes read instead of
guessing at them. It goes into your working tree uncommitted. The end of
the run offers to land it, and anything else the run writes, on a branch
with a draft pull request.

The 4 issues above are filed in this repo's tracker.

And this repo's task orchestrator, Cezar, is configured on this machine:
.ai/cezar/config.json is written from those bindings, its base branch
taken from the branching model above. That directory is git-ignored, so it
does not arrive with a clone. The file is shown before it is written.

Write the CLAUDE.md table, file these 4, and configure Cezar? (yes /
drop some / edit a title / no, default yes)

  drop some, edit a title: revise the issue list above. Neither touches
  the CLAUDE.md table, which is written exactly as printed, or not at all.
```

Every row carries `repo-setup` beside its area label: dedup and every
re-run key on it.

**Every gate variant names every write it releases**, in the order they
are written: bindings, issues, E2E scaffold, guardrail hooks,
orchestrator. A new variant inherits the rule.

| Effect | Named when |
|---|---|
| Bindings | Always |
| Issues | The tracker is GitHub Issues |
| Orchestrator | The `Task orchestrator` row names a supported orchestrator and this machine is not configured to what the bindings derive. That covers the developer who just answered and every later clone |
| E2E scaffold | The E2E question was answered yes |
| Guardrail hooks | The hooks question was answered yes. [hooks.md](hooks.md#the-question) holds its sentence |

The orchestrator sentence never says *because you named Cezar*: most
readers cloned a repo where someone else did. A `none`, `unknown` or
absent row, or a machine already configured to match, leaves the effect
out.

The E2E effect has two wordings, picked by step 2's `present` or `absent`
for `apptension-e2e-testing`:

- `present`: "And an E2E suite gets set up: `e2e-setup` proposes its
  location and layout, shown before anything is written."
- `absent`: "And E2E setup starts once its plugin is installed:
  `apptension-e2e-testing` is not loaded in this session, so setup prints
  the install line."

It releases the scaffold only. Proposing smoke tests reads and boots the
app, so approval item 7 asks it separately. The scaffold is a repo
artifact: once one developer runs it, `### E2E bindings` binds the suite,
and later clones get the found line in place of the question.

The `Already filed, skipping`, `Could not determine`, `Installing
instead`, and on `solo` the `Not filed, this repo is not ours` lines are
part of the gate. They show what a bare "filing 4 issues" hides.

On `solo`, print the held-back entries, each with what it is: `Not filed,
this repo is not ours: automated-review-workflow (an automated code review
on every pull request), intake-workflow (labelling and duplicate-checking
newly opened issues)`.

**The default is `yes`.** Both tables are on screen immediately above a
question that names its effects in full, so the default is a deliberate answer,
and the common case is an operator who read the tables and agrees.

**`drop` and `edit` revise the issue table and re-prompt.** An
all-or-nothing prompt gets answered `no` when one row does not apply,
losing the rest. The prompt says neither touches the bindings, since two
bare verbs beside a sentence about a file read as if they might.

| Answer | Result |
|---|---|
| `yes` | Run the post-approval sequence in step 5 |
| `drop some`, `edit a title` | Revise the issue table and print the prompt again |
| `no` | Write nothing, create no label, file nothing, and go to step 6. `no` declines bindings and issues together, and the E2E answer with them: a `not adopted` it composed stays unwritten |

## Non-GitHub tracker

A tracker setup cannot file into gets no issue table. Print the bindings
and the backlog as a markdown table, saying plainly that setup cannot file
into that tracker, then:

```
One thing happens if you confirm. This repo's CLAUDE.md gains a
"### Dev flow bindings" section: a short table of this repo's own values
(default branch, the commands that verify a change, the tracker) that
these processes read instead of guessing at them. It goes into your
working tree uncommitted. The end of the run offers to land it on a branch
with a draft pull request.

Nothing above gets filed. This repo's tracker is not one setup can file
into, so the list of gaps is yours to carry over wherever you track work.

Write the CLAUDE.md table? (yes / no, default yes)
```

Under Jira the prompt also names the server entry, per
[jira.md](jira.md#the-bindings-only-prompt). The orchestrator, E2E and
guardrail hooks effects apply on the same terms as the GitHub variant, and
the question names each one that applies, such as `Write the CLAUDE.md
table and configure Cezar?` or `Write the CLAUDE.md table, set up E2E and
turn on the guardrail hooks?`.

`yes` runs the effects named, and no `gh` call goes to the tracker: not
the label create, not an issue. `no` writes nothing. There is no `edit`:
this path has no issue table. A human who wants another value edits the
written section afterwards, or answers `no` and says what it should be.

The backlog lists every gap, including those step 0 held back on `solo`,
marked as the owner's call. Nothing is filed here, so the printed list is
the only place a gap appears.
