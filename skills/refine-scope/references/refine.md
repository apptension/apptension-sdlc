# Refine the scope

Read when the scope owner, or someone who speaks for them, refines a ticket
before anyone builds it. The **operator** is the person running the session.

`refine-iteration` runs this operation once per ticket. It passes who
answers, the **passed answers**, which are scope owner decisions it already
holds for this ticket, and the questions already sent to the scope owner.
Steps 2 to 4 say where each one enters.

## 1. Read the ticket

Resolve the tracker with
`uv run --project "$T" sdlc-tools tracker resolve <ticket reference>`,
acting on its output as `run-preflight`'s `Resolve the tracker` says. The
command runs the Jira site and key checks: this operation writes to the
ticket, and a wrong site is another company's Jira. A stop there ends the
run. Then read the ticket through the tracker skill's `Read the ticket`,
and settle the ticket's **state**, the first row that holds:

| State | How to tell |
|---|---|
| Closed | The read says closed, or the Jira status is a done status |
| Started | An open pull request closes the ticket, or its status reads In progress or later |
| Planned | The tracker skill's `Find the plan handoff` returns one |
| Open | Anything else |

Jira's read carries the status. Under GitHub, the tracker skill's `Read
the state` returns both: `board.status` is the card's Status on the board
the bindings' `Board` row names, and `openPullRequests` lists the open pull
requests that close the ticket.

A `board.status` of `null`, from no `Board` row or no card on that board:
the board says nothing, and the table still decides. A closed ticket stays
Closed. Started then rests on an open pull request, or on the scope owner
saying someone has started it.

Done when the body, every comment and the state are in hand.

## 2. Settle who answers

Settle this once per run, before any product question. When the caller
passed who answers, take it and go to step 3. When `refine-iteration` runs
this step alone, ask the question, hand back which of the three answers
holds, and leave the second table's actions to it. Read the
[recorded owner](marker.md#the-recorded-owner) and the operator's login,
`gh api user --jq .login`, then take the first row that holds:

| Case | Do |
|---|---|
| A GitHub ticket, and the login equals the recorded handle, ignoring letter case and a leading `@` | The operator is the scope owner. Ask nothing |
| A recorded owner, in any other case: no match, a failed login read, or a Jira ticket | Ask the first question below |
| No recorded owner | Ask the second question below |

> This repo records <owner> as the scope owner. Are you <owner>, do you
> speak for them, or neither?

> Who is the scope owner for this ticket: you, someone you speak for, or
> someone else? Name them.

When the login read failed, the same question also asks which name to
record for the operator.

| Answer | Do |
|---|---|
| The operator is the scope owner | Run every step below |
| The operator speaks for the scope owner | Run every step below. The operator's answers are the scope owner's, and the marker names both, per [the owner line](marker.md#the-owner-line) |
| Neither | Run step 3. Draft every gap, each delegated decision and the three checks that need the scope owner as questions in one comment that [mentions the scope owner](marker.md#mention-the-owner). Show the operator the draft, and on their approval post it as step 6 posts a drafted question. Write no body, no follow-up ticket and no marker: the run ends there, Not ready |

With no recorded owner, the answer counts for this run. Close the run by
saying that `setup` records the scope owner when asked, so the next run
can name them.

Done when the scope owner is named and the operator is the owner, speaks
for them, or is neither.

## 3. Find the gaps

Run every check in [the-bar.md](the-bar.md), the three that need the scope
owner included. Each gap becomes one product question.

A [delegated decision](the-bar.md#decisions-delegated-to-the-design-gate)
is no gap. Name each one to the scope owner and ask whether it stays with
the design gate. One they keep delegated stays in the body as written and
goes on the marker. One they answer now is a decision like any other, and
step 5 writes it into the body.

For `Not already built`, when the session runs in the product's own
repository, search it for the behaviour the ticket asks for, and put what
you find in front of the scope owner with the question.

A gap or delegated decision that a passed answer settles is a decision
already made: step 5 writes it, and step 4 asks nothing about it. When the
caller says the ticket's marker matches, run `scope marker` on step 1's
read, per [marker.md](marker.md#find-the-newest-marker). When it still
matches and no newer comment changes the scope, the checks passed in an
earlier refinement: skip them, and take the passed answers and questions as
the only ones. Otherwise run every check.

Done when every check has passed or produced its gaps.

## 4. Ask the product questions

Ask the scope owner one product question at a time, and wait for each
answer. Name the gap, quote the words that fail, and offer the readings the
ticket suggests:

> Terms defined: "venue" and "partner" both appear, and the partner page is
> the venue's page. Can a user follow a venue that is not a partner, or are
> they one thing?

Keep every question on WHAT the ticket delivers: rules, limits, terms, and
what the user sees. Stack, files, data model and approach stay with the dev.
An answer that names a technical choice runs the `Technical choices cited`
check: ask which client or contract requirement makes the choice. With one,
the criterion cites it. Without one, the choice leaves the criteria, and the
dev makes it.

A question only someone outside the session can answer, such as the client
or legal, does not block the others. Draft it as a comment that names who
must answer, and continue. One only the scope owner can answer
[mentions them](marker.md#mention-the-owner). A stand-in can send any
question to the scope owner this way. Put every question that goes out on
one ticket in one comment, with each question the caller passed as sent to
the scope owner, which needs no second asking here. A question an earlier
comment on the ticket already asks is still asked in the session. When it
stays unanswered, it is not posted a second time.

A no to `Scope agreed`, or a yes to whether the product already does this,
ends the refinement: post a
[Left out comment](marker.md#the-left-out-comment), write no body and no
marker, and say that an already-built ticket can be closed.

Done when every gap has a decision or a drafted question for someone else,
or the ticket is left out.

## 5. Draft the new body

Write each decision into the part of the body it governs: a rule into the
criterion that needs it, a term's meaning where the term first appears, an
edge case as its own criterion. A yes to `Scope agreed` takes out the words
that put the release in doubt. Remove an open-questions section once every
question in it has a decision. Keep the ticket's own sections and wording
wherever no decision touches them.

Show the scope owner the whole draft, and the drafted questions for others,
and wait for their approval. A change they ask for goes into the draft, and
the whole draft goes back to them. When no decision changes the body, say
that the body stays as written, link it, show the decisions the marker will
record, and ask for approval of those. Step 6 then edits no body.

Done when the scope owner has approved the draft.

## 6. Write by state

Read the ticket again through `Read the ticket` first. The interview can
take a while, and someone may have edited the body, commented or changed
the status since step 1. When anything changed, settle the state again,
show the scope owner what changed, fold it into the draft, and get their
approval of the new draft before writing. Never write over an edit the
scope owner has not seen.

| State | Write |
|---|---|
| Open | Write the body through the tracker skill's `Edit the body` |
| Planned | The same as Open. Then tell the scope owner the ticket's Plan handoff was written against the old body, name it by its date, and explain the [freshness rule](marker.md#plan-handoff-freshness) |
| Started | Keep the body. Post the change as a comment through the tracker skill's `Post a comment`, opening with a mention of the assignee: what changes in which criterion, and why. When the owner brings back a ticket that a comment took out, the comment says it is back in the release, and is posted even when no criterion changes. Then offer a follow-up ticket for the change through `issue-authoring`, which drafts it and files it on the scope owner's yes |
| Closed | Keep the body. File a follow-up ticket for the difference through `issue-authoring`, on the scope owner's yes. The rest of this step and step 7 apply to the follow-up ticket |

Post each drafted question for someone else through `Post a comment`. The
comment stays fully visible, with no `<details>` block. A ticket with a
question still out ends here, Not ready, with no marker: the scope owner
runs `Refine the scope` again once the answer lands.

Done when the body, the comment or the follow-up ticket is written, and
every drafted question is posted.

## 7. Post the marker

Runs when the written body passes every check and no question is out. A
comment that took the ticket out does not count once the owner has agreed
it, because the marker ends it. The step covers the Open and Planned states, and the follow-up ticket of the Closed
state. A Started ticket gets no marker, because its body stays as it was.

1. Read the ticket again through `Read the ticket`.
2. Hash that body, per [marker.md](marker.md#the-body-hash).
3. Post the marker through `Post a comment`, in the format in
   [marker.md](marker.md#format).

Done when the marker is posted, or the step does not run for this state.
