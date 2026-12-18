# Refine the scope

Read when the scope owner, or someone who speaks for them, refines a ticket
before anyone builds it. The **operator** is the person running the session.

`refine-iteration` runs this operation on a group of tickets. It passes who
answers and, for each ticket, the **passed answers**, which are scope owner
decisions it already holds, the questions already sent to the scope owner,
and what its search of the code found. Steps 2 to 4 say where each one
enters. Run steps 1 to 3 on each ticket, steps 4 and 5 once over the whole
group, then steps 6 and 7 on each approved ticket in the order passed. A
draft sent back for changes holds only itself and the tickets that wait on
it.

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
| Neither | Run step 3. Draft every gap, each delegated decision, `Scope agreed`, `Not already built` and `Technical choices cited` as questions in one comment that [mentions the scope owner](marker.md#mention-the-owner). Show the operator the draft, and on their approval post it as step 6 posts a drafted question. Write no body, no follow-up ticket and no marker: the run ends there, Not ready |

With no recorded owner, the answer counts for this run. Close the run by
saying that `setup` records the scope owner when asked, so the next run
can name them.

Done when the scope owner is named and the operator is the owner, speaks
for them, or is neither.

## 3. Find the gaps

Run every check in [the-bar.md](the-bar.md), the ones `Check the scope`
leaves out included. Each gap becomes one product question.

A [delegated decision](the-bar.md#decisions-delegated-to-the-design-gate)
is no gap. Name each one to the scope owner and ask whether it stays with
the design gate. One they keep delegated stays in the body as written and
goes on the marker. One they answer now is a decision like any other, and
step 5 writes it into the body.

For `Not already built`, when the session runs in the product's own
repository, search it for the behaviour the ticket asks for, and put what
you find in front of the scope owner with the question. Search for
`Displaced behaviour` in the same pass. When the caller passed what its
search found, use that and search no further.

A gap or delegated decision that a passed answer settles is a decision
already made: step 5 writes it, and step 4 asks nothing about it. When the
caller says the ticket's marker matches, run `scope marker` on step 1's
read, per [marker.md](marker.md#find-the-newest-marker). When it still
matches and no newer comment changes the scope, the checks passed in an
earlier refinement: skip them, and take the passed answers and questions as
the only ones. Otherwise run every check.

Done when every check has passed or produced its gaps.

## 4. Ask the product questions

Ask the scope owner in rounds. A **round** is one message that holds every
open question whose wording no other open question can change. Each question
has its own number and takes its own answer: offer no pick that settles
several at once. Then wait for the answers.

- A question that waits on another one's answer goes in a later round, and
  so does a question an answer raises. Drop a waiting question that an
  answer makes pointless.
- When the question tool holds fewer questions than the round, send the
  round as several cards, one straight after the other.
- Take every answer given. A question left without one goes in the next
  round.
- When an answer needs a design, such as how two views share a page, offer
  leaving it to the design gate as one of the answers. A question left there
  is a [delegated decision](the-bar.md#decisions-delegated-to-the-design-gate).

For each question, name the gap, quote the words that fail, and offer the
readings the ticket suggests. In a group, name the ticket too:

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
ends the ticket's refinement, whatever else the round answered: post a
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

### Check the draft

Run it on every draft with a change in it, before the scope owner sees it.

1. **First pass.** Run every check in [the-bar.md](the-bar.md) on the draft,
   reading it as someone who has only the draft. `Scope agreed` and `Not
   already built` have their answers. `Displaced behaviour` searches again
   only for something the new text removes, replaces, moves or limits. A
   thing step 3 missed is still a gap when you notice it here. With no
   repository to search, the scope owner answers that check once for each
   item on its first list. When an answer removes or replaces something else
   the product has, ask what depends on it, and what happens to each of those
   things. One question covers every such item. Three kinds of item raise no
   further question: one whose dependents the owner already gave, a dependent
   the owner said goes too, and one that an answer only moves or limits.
2. **Second pass.** Read each decision against the others and against the
   criteria it touches. A decision can open a question the old body did not
   have:
   - two things now share one page, list or limit, and the draft does not
     say how they combine: "Orders shows the live map" and "Orders has the
     search" leave open whether the search filters the map;
   - something moved, and the draft does not say how a user finds it in its
     new place;
   - one thing takes over another's role, and the draft does not say what
     happens to a part of the role it lacks today: "Reports becomes the home
     page" leaves open where a user starts an order, when only the old home
     page has that button;
   - something new has no rule for which items it shows, how many, or what
     happens when a user selects it.

Two gaps from the first pass are **held**: they raise no new question, and
the draft goes on to approval with them. Step 7 then posts no marker.

- A gap whose question already goes to someone outside the session.
- A `Dependencies ready` gap. For a dependency in the same group, read its
  draft in place of its body.

Every other gap from the first pass is a question. Keep one from the second
pass only when all of these hold:

- an answer given in this refinement opened it. Name that answer with the
  question. What the old body already left unsaid, and the checks passed,
  needs no note: the design gate raises it from the ticket, with a proposal;
- two people could build the draft in different ways, and a user would
  notice;
- today's behaviour does not settle it. A part of the product the draft does
  not mention stays as it is today. Two parts that behave differently today
  settle nothing when the draft joins them.

Spacing, wording and style stay with the dev.

Each kept question is a product question. Ask them in another round of step
4. The body names each one left to the design gate: "Decide at the design
gate: whether the search filters the map". Then check the new draft.

Done when a pass over the draft finds no new question and no gap that is not
held.

### Get the approval

Show the scope owner the whole draft, the decisions the marker will record,
and the drafted questions for others, and wait for their approval. Point out
each line of the draft that no answer gave. A group's drafts go in one
message, or on several cards when they do not fit, and each draft takes its
own approval. A change they ask for goes into that draft, which is checked
again and goes back to them whole. When no decision changes the body, say
that the body stays as written, link it, show the decisions the marker will
record, and ask for approval of those. Step 6 then edits no body.

Done when the scope owner has approved the draft. In a group, each approved
draft goes on to step 6.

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
