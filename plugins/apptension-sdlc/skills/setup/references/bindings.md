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
| Task orchestrator | <orchestrator>: `<dispatch command>`, config in `<config path>` |
| E2E | `<spec dir>` \| not adopted \| unknown |
| Product vision | `<path>`, … \| unknown |
| Code conventions | `<path>`, … \| unknown |
```

## Reserved labels

The heading and all seventeen row labels are reserved. Consumers match a
label verbatim: one looking for `Default branch` and finding `Main branch`
reads the row as absent. Rows such as `Code host`, `Issue tracker`, `CI
provider` and `Stack` carry step 1's detection into the written record, so
a later consumer has a label to match. A repo may add rows of its own.
Values are the repo's own; labels are fixed.

`Manual review trigger` is an optional label, written only when a
human names the comment. See [`Manual review trigger`](#manual-review-trigger).

`Scope refinement` is an optional label, written only when a human asks
for it. See [`Scope refinement`](#scope-refinement).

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
which `implement-issue` steps 4 and 10 move through, the optional `Ready`,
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
