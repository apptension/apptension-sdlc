---
name: refine-scope
description: Scope readiness for a ticket, run by name by the scope owner or called by run-preflight, plan-issue, implement-issue and refine-iteration. Takes one ticket; a whole iteration or sprint goes to refine-iteration. Refines a ticket's scope through product questions, writes each decision into the body, and posts a Scope refined comment; checks whether a ticket is ready to build; or shows the design gate's product decisions on one slate, to accept, send back or go through one at a time; or writes acceptance criteria the design gate changed back into the body.
---

# Refine the scope of a ticket

A ticket is ready to build when its body says what to deliver and nobody
has to ask what it means. This skill owns every rule about that. Other
skills call it by operation and state no scope rule of their own.

Three words carry the skill:

- **Product question**: a question about WHAT the ticket delivers, its
  rules, terms, limits and what the user sees. The scope owner answers it.
- **How**: everything the dev owns, the stack, the files, the approach,
  the data model. This skill asks no how question and writes no how answer.
- **Scope owner**: the person who decides what a ticket delivers, often a
  PM or the client's product lead. The optional `Scope owner` binding
  [records who that is](references/marker.md#the-recorded-owner).

The ticket is a GitHub issue or a Jira ticket. **The tracker skill** is
`manage-github-issue` or `manage-jira-ticket`, per the tracker the ticket
lives in. If the tracker skill is missing from the session, stop and say
`apptension-sdlc` has to be installed in this harness.

## The tool

The mechanical reads run `sdlc-tools`, which ships in `tools/sdlc-tools/`
beside this `SKILL.md`: resolving the tracker, the bindings, the body
hash, and the newest `**Scope refined**` comment. When that directory is absent, **stop**
and say `apptension-sdlc` has to be reinstalled, because the install is broken.

```text
T=<the directory holding this SKILL.md>/tools/sdlc-tools
uv run --project "$T" sdlc-tools <command>
```

`--help` on any command gives its output fields. Exit 1 means `git` or
`gh` failed and exit 2 is a wrong call: either one stops the operation, with
the `error:` and `hint:` lines reported. From `sdlc-tools bindings`, exit 2
also means a bindings row holds a value outside its list, which the human
fixes.

## Operations

The caller names the operation, or the scope owner asks by intent ("refine
GA-240", "is #14 ready to build"). Read its reference and follow it. Each
reference ends on its own completion criterion.

| Operation | Run when | Read |
|---|---|---|
| Refine the scope | The scope owner refines a ticket before anyone builds it, or `refine-iteration` refines each ticket of an iteration | [references/refine.md](references/refine.md) |
| Check the scope | A skill or a human needs a read-only verdict: ready, not ready, or changed since refined | [references/check.md](references/check.md) |
| Confirm product decisions | `plan-issue`'s design track has read the code and holds the product decisions its design needs: show them on one slate, to accept, send back to the scope owner, or go through | [references/decisions.md](references/decisions.md) |
| Route a product question | `Confirm product decisions` classifies a decision, goes through its slate one decision at a time, or sends decisions back | [references/route.md](references/route.md) |
| Write approved criteria | `plan-issue` holds an approved design-track plan whose Criteria changes list is not empty: write the approved criteria into the body, on the human's yes | [references/write-back.md](references/write-back.md) |
| Plan handoff freshness | `plan-issue` under `dev-flow` or standalone `implement-issue` checks a handoff against the newest refinement | [references/marker.md](references/marker.md#plan-handoff-freshness) |

The first two operations judge the ticket against
[references/the-bar.md](references/the-bar.md), the one list of checks a
ticket must pass. The same file holds the
[set-level checks](references/the-bar.md#set-level-checks), which a caller
that has read every ticket of an iteration runs across them. The
`**Scope refined**` comment that records a refinement, and how it names the
scope owner, is defined in [references/marker.md](references/marker.md).

## Order between operations

- `Refine the scope` ends on a ticket that passes `Check the scope` as
  Ready, or on a visible comment for whoever acts next: the assignee of a
  started ticket, or the person who must answer a question.
- `Check the scope` writes nothing, so a caller can run it at any point.
- `Confirm product decisions` runs from the design gate, after `Check the
  scope` let the run start. A decision the body
  [delegates to the design gate](references/the-bar.md#decisions-delegated-to-the-design-gate)
  passes `Check the scope`, which lists it with its Ready verdict, and goes
  on this slate. It ends on the plan's Product decisions list,
  or on a send back and the end of the caller's run. It runs `Route a
  product question` for every decision it goes through or sends back.
- `Write approved criteria` runs after the human approves the plan, and
  before `implement-issue` starts or a Plan handoff is posted.
