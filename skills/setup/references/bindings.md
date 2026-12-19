# The bindings section

Read at step 4, to compose the `### Dev flow bindings` section.

## The template

A section written fresh opens with one neutral sentence, so a reader who
arrives cold can tell what the table is for and what keeps it current.
Every value is a placeholder: fill each from step 1 and copy none. `Board`
is the row most often transcribed instead of probed, and a project carried
over from an example points at somebody else's project.

```markdown
### Dev flow bindings

Concrete values for this repo, in one place so every contributor, human
or agent, reads the same ones. Rows are matched by label, so update a
row's value when the thing it names changes, rather than its label.

| Binding | Value |
|---|---|
| Default branch | `<default branch>` |
| Branching model | <model>: feature branches off `<branch>`, pull requests based on `<branch>` |
| Code host | <host> |
| CI provider | <ci provider> |
| Issue tracker | <tracker> |
| Tracker statuses | <stage> → `<status>`, <stage> → `<status>` |
| Stack | <language and runtime version>, <package manager>, <framework> |
| Verification | `<command>`, `<command>` |
| Automated reviewer | `AUTOMATED_REVIEWER=<claude or codex>` |
| Automated review blocks merge | `yes` \| `no` \| unknown |
| Commit convention | <convention> |
| Specs and plans | `<specs path>`, `<plans path>` |
| Board | **<project title>** / <view name>, <owner kind> `<owner>`, project #<number>, view #<view number> |
| E2E | `<spec dir>` \| not adopted \| unknown |
| Product vision | `<path>`, … \| unknown |
| Code conventions | `<path>`, … \| unknown |
```

## Reserved labels

The heading and all sixteen row labels are reserved. Consumers match a
label verbatim: one looking for `Default branch` and finding `Main branch`
reads the row as absent. Rows such as `Code host`, `Issue tracker`, `CI
provider` and `Stack` carry step 1's detection into the written record, so
a later consumer has a label to match. A repo may add rows of its own.
Values are the repo's own; labels are fixed.

`Manual review trigger` is an optional label, written only when a
human names the comment. See [`Manual review trigger`](#manual-review-trigger).

`Autofix push cap` is an optional label that a human adds by hand. See
[`Autofix push cap`](#autofix-push-cap).

`Review comment` is an optional label that a human adds by hand. See
[`Review comment`](#review-comment).

`Code review skill` is an optional label that a human adds by hand. See
[`Code review skill`](#code-review-skill).

`Feature map` is an optional label that a human adds by hand: the
directory of feature files `sdlc-tools system-diff` reads, for a repo that
keeps them outside the `Verification skill`'s `features/` directory. Write
the directory in backticks. When the row holds other backticked words,
`system-diff` takes the first one that is a directory in the repo.

`Scope refinement` is an optional label, written only when a human asks
for it. See [`Scope refinement`](#scope-refinement).

`Scope owner` is an optional label, written only when a human asks for
it. See [`Scope owner`](#scope-owner).

`Auto-merge` is an optional label, written from the gate's answer when no
row exists. See [`Auto-merge`](#auto-merge).

`PR state on open`, `In review move`, `Orchestrator branch` and `Base sync`
are optional labels that a human adds by hand. See
[Pull request lifecycle rows](#pull-request-lifecycle-rows).

Deviations get their own rows (`Issue tracker | Jira, project key ABC,
site abc.atlassian.net`), so the next reader sees the deviation instead of
inferring it from a hole.

## `Product vision` and `Code conventions`

Each value is one or more backticked repo-relative paths, comma separated,
or `unknown` when the repo has none:

    | Product vision | `VISION.md` |
    | Code conventions | `CONVENTIONS.md`, `DESIGN.md`, `AGENTS.md#Code style` |

A section of another file is written `<file>#<Heading>`. `plan-issue`
and `implement-issue` each read both files, before planning and before
editing. Setup resolves both per
[audit.md](audit.md#vision-and-conventions-discovery).

## `Issue tracker`

`run-preflight` reads this row with a parser, so its value takes one of
these shapes. Letter case does not matter outside the keys:

| Tracker | Value |
|---|---|
| GitHub | `GitHub Issues`, or `GitHub` |
| Jira, one project | `Jira, project key ABC, site abc.atlassian.net` |
| Jira, two projects | `Jira, project keys ABC and XYZ, site abc.atlassian.net` |
| Jira, three or more | `Jira, project keys ABC, DEF and XYZ, site abc.atlassian.net` |

A key is upper-case letters, digits and underscores, starting with a
letter. The site is
the host alone, with no `https://`. Any other value stops pre-flight with a
question that names this row.

## Several Jira projects

A repo that takes tickets from more than one project on the same site
lists every key in the one row, the default project first:

    | Issue tracker | Jira, project keys ABC and XYZ, site abc.atlassian.net |

Three or more read `project keys ABC, DEF and XYZ`. A single-key row stays
as written: it is the one-key case of the same row. Projects on two sites
need two server entries, and this row records one site.

## The `E2E` row

`E2E` is the one row whose value another skill's section owns. `e2e-setup`
owns `### E2E bindings` (its `Location`, `Convention`, `Auth scheme`,
`Linter` and `TypeScript` rows) and writes it directly. It also writes the
spec dir into this section's `E2E` row, when that row exists, on a run that
sets up or confirms a suite. Setup fills `E2E` from that section's `Location` row at step 1, per
[detect.md](detect.md#verification-and-e2e), and writes `not adopted` or
`unknown` from the gate's E2E question. The two sections share no other
rows, and each skill probes for its own heading before writing.

## `CI provider` reads `none`

`none` records a human's confirmation that no CI runs on pull requests,
given at the gate. `pr-checks` then reads a head with no checks as green.
`unknown` means setup found no CI it knows, which an unsupported provider
also produces, so `pr-checks` still reports a head with no checks there.

`none` stands until a human changes it. Detection replaces it when it finds
CI configuration it knows. A repo that adds CI through any other provider
changes the row to that provider in the same change, since setup cannot see
that provider.

## `Manual review trigger`

A repo whose reviewer runs only on request records the comment that starts
a round and the account whose review answers it:

    | Manual review trigger | `@codex review` comment, posted only on the human's OK; answered by `chatgpt-codex-connector[bot]` |

The account is the review author's login as the REST API reports it, read
off a review that reviewer already posted. The mention in the comment is
often not that login.

`pr-checks` reads it as a sign that no round arrives on its own. It hands
off a green pull request with every thread answered, and asks the human
before it posts the comment. A repo whose reviewer runs on every push has
no such row.

## `Automated reviewer` and `.ai/sdlc/overlay.yaml`

`sdlc-tools pr status` resolves automated reviewers from two sources, with
the client overlay taking precedence:

- **External review apps in `.ai/sdlc/overlay.yaml`.** Declare a `review`
  mapping with a `reviewers` list. Each entry holds a required `login` (the
  GitHub account that posts submitted reviews) and an optional `check` (the
  status check name to wait for on every head commit). Omit `check` for an
  intermittent app that does not report a check on every head. An empty list
  (`reviewers: []`) declares no automated reviewers. Declaring
  `review.reviewers` in `.ai/sdlc/overlay.yaml` overrides the
  `Automated reviewer` binding row; a `review` mapping without `reviewers`
  leaves the binding row in effect.
- **Bundled review workflow in `Automated reviewer`.** When the overlay does
  not declare `review.reviewers`, `pr status` recognises `claude`, `codex`,
  `AUTOMATED_REVIEWER=claude`, and `AUTOMATED_REVIEWER=codex` (ignoring letter
  case and optional single backticks) as the bundled workflow, counting
  `github-actions[bot]` reviews and waiting for the `Automated Code Review`
  check.
- **No CI reviewer.** When the overlay does not declare `review.reviewers`, an
  absent `Automated reviewer` row, `unknown`, or a no-reviewer wording such as
  `none`, `None in CI`, `not configured`, or `disabled` expects no CI round or
  review check; with no `Review comment` row and no `Manual review trigger`, a
  green pull request with no open thread settles.

When `.ai/sdlc/overlay.yaml` does not declare `review.reviewers` and
`Automated reviewer` holds a value that matches neither the bundled workflow
nor a no-reviewer wording, `sdlc-tools inspect` emits a warning naming the row
so a hand-written binding does not silently drop `Automated Code Review`
waiting.

## `Review comment`

A repo whose review workflow publishes each round as a pull request
conversation comment, not as a submitted review, records the text every
such comment holds and the account that posts it:

    | Review comment | `<!-- automated-review -->` from `github-actions[bot]` |

The text is the row's first backticked span, and the account defaults to
`github-actions[bot]`. Pick text no other comment from that account
holds, such as a hidden HTML marker. A comment that names the head SHA
alone also matches other bots' comments, such as an acceptance-criteria
check.

`pr-checks` counts each matching comment as a review round. The newest
one naming the head SHA puts a round on the head, and its bullet lines
are findings that hold the pull request until the author replies. Setup
never writes or changes the row: no configuration shows a comment's
shape.

## `Code review skill`

A repo that wants its own pre-PR review names the skill that runs it:

    | Code review skill | `team-review` |

The skill name is the row's first backticked span. `implement-issue`
hands that skill the review request `review-change` takes and expects the
result `review-change` returns: an edge-case grid with every axis marked,
a verdict on each why note the request lists (`kept`, `reopened`, or
`undone`, which is Blocking), findings graded Blocking or Non-blocking
with `path:line`, and each finding it dropped, with its `path:line`, the
defect it claimed, its grade and the reason, or `none`. A result without them, or a skill the session does not
have, runs `review-change` instead. An unapproved protected path stays Blocking whichever skill
reviews. An absent row runs `review-change`. Setup never writes or changes
the row.

## `Autofix push cap`

A repo that wants a different push budget for `pr-checks` than the default
of 5 records it as a positive integer:

    | Autofix push cap | 8 |

`pr-checks` counts every push to a pull request's head branch after the
pull request opened. Once the count reaches the cap, each further push
needs the human's yes. Setup never writes or changes the row. Without it,
or with `unknown`, the cap is 5.

## `Scope refinement`

When a human asks to require scope refinement before work starts, write:

    | Scope refinement | required |

This requires a Scope refined comment for Open and Planned tickets.
Started tickets without a marker get every ticket-only check and no
required-marker gap, because refinement cannot post a marker for them.

Keep an existing row on a re-run. Otherwise leave it absent, including in
a fresh section. `refine-scope`'s `Check the scope` owns what this setting
requires and the fallback when the row is absent. `run-preflight` calls
that operation before anyone is assigned or the ticket moves.

## `Scope owner`

When a human asks to record who decides what tickets deliver, write that
person's handle in backticks, with an optional name or role after it:

    | Scope owner | `@octocat` (Product lead, Acme) |

Under a GitHub tracker the handle is a GitHub login with its `@`. Under
Jira it is the person's name as Jira shows it. Ask for the handle when the
request does not give one.

Keep an existing row on a re-run, and change it only when a human asks.
Otherwise leave it absent, including in a fresh section. `refine-scope`
reads the row to tell the scope owner from a stand-in and to address the
questions it posts, and asks who the scope owner is when the row is absent.

## `Auto-merge`

An optional switch for repositories that allow qualified pull requests to
merge automatically. Values are `off` and `on`, ignoring letter case, with
optional surrounding single backticks:

    | Auto-merge | off |

Absent or blank means `off`. `sdlc-tools inspect` reports any other value as
an error; an absent or blank row is neither an error nor a warning. With no
row, or a blank one, and `Code host` GitHub, the gate asks, and setup writes the answer, `off`
by default. Setup never changes an existing row. With `off` or absent, a
human merges. With `on`, `pr-checks` checks each reviewed head with
`sdlc-tools pr auto-merge check` and arms, disarms, or leaves GitHub's
auto-merge. Arming also requires `Automated review blocks merge` to read
`yes` and `sdlc-tools pr auto-merge ready` to read `yes`: the repository
allows auto-merge and squash merging, and the base branch requires the
`Automated Code Review` status check. When the row reads `on`, the gate
prints each of those that does not hold, with its fix. See
[detect.md](detect.md#auto-merge-readiness).

## Pull request lifecycle rows

Four optional rows set how a pull request moves through its life. Setup
never writes them: a human adds each one by hand, and a re-run keeps it as
it is. `sdlc-tools bindings` reads them into its `policy` object. A value
matches ignoring letter case and one pair of surrounding backticks, and an
absent, blank or `unknown` row takes its default:

    | PR state on open | ready |

| Row | Values | Default | Effect |
|---|---|---|---|
| `PR state on open` | `draft`, `ready` | `draft` | `ready`: `implement-issue` opens the pull request without `--draft` |
| `In review move` | `agent`, `workflow` | `agent` | `workflow`: `implement-issue` moves nothing to In review, under GitHub and Jira, because the repo's own workflow makes that move |
| `Orchestrator branch` | `new`, `keep` | `new` | `keep`: in a worktree an orchestrator created, `implement-issue` works on the branch already checked out and cuts none, unless that branch is detached or is the integration branch |
| `Base sync` | `first push`, `every push` | `first push` | `first push`: the merges `implement-issue` makes before the pull request opens bring the integration branch in, and after it opens `pr-checks` merges the integration branch in again only for a conflict, a red check the base already fixed, or, with `Auto-merge` `on`, a target-branch `.ai/sdlc/` change. `every push`: `pr-checks` merges it in before every push |

A value outside a row's list makes `sdlc-tools bindings` exit 2 with an
`error:` line naming the row. Every skill that reads the Dev flow bindings
stops on it until a human fixes the row. Setup reports the row and asks the
human to fix it by hand before it goes on. `pr-checks`' auto-merge reads
treat it as any failed read and leave auto-merge unarmed. `sdlc-tools
inspect` reports such a row as an error.

## `Board` names a view

A GitHub Project holds several views, and more than one can be a board
(`BOARD_LAYOUT`). The row keeps the project identity `dev-flow` reads
(title, owner, number) and adds the view. The gate chooses the view: see
[gate.md](gate.md#resolving-the-board-view).

The row records no IDs. Each run that moves a card looks up the project ID,
the Status field and its options from the owner and number, through the
tracker skill's `Move the ticket`, so the row stays correct when a field or
option changes. Cards move by the project's Status field, since
`gh project item-edit` takes no view.

## `Tracker statuses`

Under Jira, a ticket moves by the project's own status names. The row maps
this workflow's stages to them:

    | Tracker statuses | Ready → `Selected for Development`, In progress → `In Progress`, In review → `Code Review` |

The left side is this workflow's stage: `In progress` and `In review`,
which a run moves the ticket to when work starts and when its pull
request opens, the optional `Ready`,
which a standalone `plan-issue` run moves a planned ticket to, and the
optional `Backlog`, which `refine-scope` moves a ticket to when it sends a
product question back. The
right side is the project's status, backticked because it matches Jira
character for character. Under a GitHub tracker the moves are board
columns recorded in `Board`.

Under several project keys, one unprefixed set serves every key whose
workflow shares those status names. Keys whose workflows differ get one set
each, led by the key and separated by `;`:

    | Tracker statuses | ABC: In progress → `In Progress`, In review → `Code Review`; XYZ: In progress → `Doing`, In review → none |

A key with no set of its own, under a row whose sets are all prefixed,
reads as the row absent for that key's tickets.

| Value | Meaning |
|---|---|
| `none` for a stage | The workflow has no such stage, such as review living in the pull request. The stage is skipped without comment |
| `unknown` | Nobody has said yet |
| No `Ready` | Complete. A standalone `plan-issue` run skips that move and says so once |
| No `Backlog` | Complete. A product question sent back skips that move without comment |
| Row absent under GitHub | Nothing reads it, so nothing changes |
| Row absent under Jira | A stop in the flows that move tickets |

The Jira stop is the one exception to the growth rule, where a new row
falls back to the behaviour from before it existed. Under Jira nothing
moved tickets before this row, so there is no predecessor to fall back
to. Copy that exception to no other row.

## `Default branch` and `Branching model`

- `Default branch` is what the host serves: what a fresh clone checks out
  and what a pull request targets when nothing says otherwise.
- `Branching model` is where feature work starts and lands.

Under GitHub flow the rows name the same branch:

```markdown
| Default branch | `main` |
| Branching model | GitHub flow: feature branches off `main`, pull requests based on `main` |
```

Under git flow they differ, and that difference is the deviation the row
records:

```markdown
| Default branch | `main` |
| Branching model | git flow: feature branches off `develop`, pull requests based on `develop`; releases and hotfixes off `main` |
```

Consumers read one part of `Branching model`: the branch feature work
starts from and lands on. The model's name orients a human, and extra
detail such as release branches is free text. The row names a branch so a
repo whose model has no name still records one concrete fact.
