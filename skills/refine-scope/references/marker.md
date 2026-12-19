# The Scope refined comment

Read when `Refine the scope` posts the comment, or when `Check the scope`
looks for one.

The **marker** is the comment that records a refinement. It says the scope
owner agreed the ticket's scope, and pins the body they agreed to by its
hash.

## Format

```
**Scope refined** · <YYYY-MM-DD> · body <hash>

<owner line>
- <product decision, one line each>
```

- `<hash>` is the body hash below, as written after the body was edited.
- List every product decision the refinement made, the scope agreement and
  the already-built answer included. A refinement that changed nothing
  lists the checks it confirmed. A decision the scope owner leaves to the
  design gate reads `<decision> → delegated to the design gate`.
- The comment stays fully visible, with no `<details>` block, so the scope
  owner and the dev read the same decisions.
- `<owner line>` names who agreed the scope, per
  [the owner line](#the-owner-line).

## The Left out comment

The **Left out comment** records that the scope owner said no to a ticket:
it is not in the current release, or the product already does what it asks.
[The bar](the-bar.md) fails the ticket while this comment is in force.

```
**Left out** · <YYYY-MM-DD> · <not in this release | already built>

<owner line>
<the owner's reason, when they gave one>
```

Post it through the tracker skill's `Post a comment`, fully visible. On a
Started ticket, mention the assignee under the owner line. Leave the body as
it is. A ticket with a Left out comment in force gets no second one.

It is in force until a newer Scope refined comment, which says the owner
agreed the ticket after all. The owner brings a ticket back by running
`Refine the scope` on it. A Started ticket gets no marker, so there a newer
comment for the assignee that says the ticket is back in the release ends
it. Both also end a comment of the owner's own that took the ticket out.

## The recorded owner

The optional `Scope owner` row of the bindings
`uv run --project "$T" sdlc-tools bindings` prints records who decides
what tickets deliver. The **recorded owner** is the row's first
backticked span: a GitHub login such as `@octocat`, or the owner's name as
Jira shows it. Text after the span describes the person. A row that is absent, blank, `unknown` or holds no
backticked span records no owner.

## The owner line

The owner line tells a reader whether the scope owner agreed the scope
themselves or a stand-in agreed it for them. `<owner>` is the recorded
owner, or the name the operator gave when none is recorded. `<operator>` is
the login `gh api user --jq .login` prints. When that read fails, it is the
name the operator gave, or at the design gate the human who approved the
plan. Write both without a leading `@`, so that only a
question notifies the owner.

| Who agreed | Owner line |
|---|---|
| The scope owner | `Scope owner: <owner>` |
| A stand-in, the operator who speaks for them | `Scope owner: <owner>, via <operator>` |

`Write approved criteria` ends the line with `, at the design gate`:

| At the design gate | Owner line |
|---|---|
| No recorded owner | `Scope owner: <the human who approved the plan>, at the design gate` |
| A GitHub ticket, and the login equals the recorded owner, ignoring letter case and a leading `@` | `Scope owner: <owner>, at the design gate` |
| Any other case. On a Jira ticket nothing confirms that the operator is the owner, so the line names both | `Scope owner: <owner>, via <operator>, at the design gate` |

## Mention the owner

A question posted for the scope owner names the recorded owner as the one
who answers, spelled as the row spells it, `@` included, and outside
backticks: GitHub notifies nobody for a login in backticks. On Jira the
name is plain text, which may notify nobody. With no recorded owner, the
question names the scope owner by the name the operator gave, or as "the
scope owner".

## The body hash

The first 12 hex digits of the SHA-256 of the body, taken as the tracker
returns it, with every carriage return removed and no newline added at the
end. Both trackers can store a body differently from the text sent, so
always hash a fresh read, never the text you wrote.

GitHub:

```bash
uv run --project "$T" sdlc-tools scope hash <ref>
```

Jira: read the ticket with `jira_get_issue(issueKey: "<KEY>", detail:
"full", comments: "all")`, write its response to `<scratchpad>/<KEY>.json`
exactly as returned, then:

```bash
uv run --project "$T" sdlc-tools scope hash --from-file <scratchpad>/<KEY>.json
```

`<scratchpad>` is a throwaway directory outside the repository tree. A
response with a clipped comment exits 2: read the ticket again with
`comments: "all"`.

## Find the newest marker

The same `<ref>`, or `--from-file` on Jira:

```bash
uv run --project "$T" sdlc-tools scope marker <ref>
```

It takes the newest comment whose label line carries `**Scope refined**`,
whoever wrote it, and prints:

| Field | What it holds |
|---|---|
| `marker` | `null` with no marker. Otherwise its `comment` reference, `createdAt`, and the `date` and `hash` from its label line |
| `bodyHash`, `matches` | The current body hash, and whether the marker's hash equals it |
| `newerComments` | Every comment created after the marker, oldest first, other than Scope refined, Agent context and Plan handoff comments. Read each one when a check asks what changed |

The label line is the comment's first line, or the first line after a
leading `> [!NOTE]` attribution note and the blank lines below it. The
label matches anywhere on that line, since the Jira server puts its own
marker, such as `:claude:`, in front. Creation time orders the comments,
never the date in a label line, since two refinements can share a day.

Done when the newest marker and its hash are in hand, or there is none.

## Plan handoff freshness

A Plan handoff is stale when the newest Scope refined comment was created
after it. `scope marker` judges it in the same call: `handoff` names the
newest Plan handoff by its `comment` and `createdAt`, part 1's for a split
one, and `handoffStale` is `true` when the marker is newer, `false` when it
is not or there is no marker, and `null` with no handoff.

A Plan handoff is also stale when it leaves a
[delegated decision](the-bar.md#decisions-delegated-to-the-design-gate)
unanswered. The caller passes the `Delegated to the design gate` lines
`run-preflight` handed back. Read the handoff's Product decisions list: each
delegated decision needs a line there. A direct or micro handoff has no such
list, so it leaves every delegated decision unanswered.

Hand the caller the verdict and, when stale, the handoff's reference with
either the newer Scope refined comment's reference or each delegated
decision the handoff leaves unanswered.
