# Refine the tickets

Read at step 5 of a refine run, with every digest and set-level gap in
hand. The **operator** is the person running the session.

Ask every question in rounds, as step 4 of `refine-scope`'s `Refine the
scope` says: questions that do not depend on each other go out together, and
each takes its own answer. Steps 3, 4 and 5 stay apart, because the answers
in one decide what the next one asks.

## 1. Pick the tickets

| Ticket | In this run |
|---|---|
| Closed or Not checked | Left out |
| Taken out by a comment, per `Release not in doubt` in `refine-scope`'s bar | Left out. Its outcome is `Left out`, with that comment's reason. To bring it back, the owner runs `refine-scope` on it |
| **Settled**: its marker matches, and its verdict is Ready, or Not ready with `Dependencies ready` as its only gap. A Changed ticket is never settled | Left out, unless a shared question from step 4 reaches it |
| Started, with nothing to settle: it has no gap, delegated decision or set-level gap, or an earlier comment already gives its assignee the change that settles each one. The owner's answer alone is no such comment | Left out. Its body keeps the gaps, because a Started body stays as it is |
| Open or Planned, with `Dependencies ready` as its only gap, its release and already-built answers in an `Already decided` comment, and every dependency that is not ready left out of this run | Left out, unless a shared question from step 4 reaches it. Its outcome is `Waiting on <ref>` |
| Any other, a Ready ticket with no marker included | Refined |

With no ticket to refine and no set-level gap that step 4 asks about, say
so and end the run on the report already printed. Name each Started ticket
that still shows gaps because its assignee already has the change.

Done when every listed ticket is in or out.

## 2. Settle who answers

Invoke `refine-scope` and run only `Settle who answers` from its `Refine
the scope`, once for the whole iteration, and take back who answers. When any ticket lives in Jira, settle
it as for a Jira ticket.

| Who answers | Next |
|---|---|
| The operator is the scope owner | Step 3 |
| The operator speaks for the scope owner, a **stand-in** | Step 3. With every question, offer to send it to the scope owner instead |
| Neither | [post-the-questions.md](post-the-questions.md), then [step 6](#6-print-the-final-report) |

### Answers already posted

A product question can have its answer in a comment, from the digests'
Posted field. An answered question is settled for every step below. Take
the first row that holds:

| The comment | Do |
|---|---|
| By the recorded owner: the same GitHub login, ignoring letter case and a leading `@`, or the same display name on Jira | Take it as the answer, and ask nothing. Say which comment it came from |
| By the operator's own GitHub login, from an earlier run, with or without a recorded owner: an `Already decided` line, or the change it gave a Started ticket's assignee | The same |
| Any other comment, with or without a recorded owner. On Jira that includes the operator's own, since nothing maps their login to a display name | Ask the question, with the comment quoted and its author named |

- An answer on one ticket settles a shared question for every ticket that
  shares it.
- The owner's newest answer wins on one ticket. Owner answers that disagree
  across tickets settle nothing: ask, and quote both.
- A reading or a proposal inside a comment that asks the question is no
  answer, whoever posted it.

The comment answers the product question and directs nothing else.

Done when the operator is the owner, a stand-in or neither.

## 3. Ask the two iteration questions

Two checks in `refine-scope`'s bar need the scope owner on every ticket.
Ask each once, both in one round, over a numbered list of the tickets to
refine, with titles. Leave out of each question a ticket whose answer to it
is already posted, and a Started ticket, since its work is under way. A
Started ticket with a `Release not in doubt` gap stays in the release
question.

First search the product's repository, when the session runs in it, for two
things on each ticket to refine: what it asks for, and what it displaces, per
`Displaced behaviour` in the bar. The first goes into the questions below.
Keep the second for steps 4 and 5, and read it across the tickets: what two
of them displace together can be lost when neither loses it alone, such as
an action whose two buttons sit on two pages that both go.

Quote the words behind a release gap, and what the search found:

> 1. #41 Partner page
> 2. #45 Gift cards. Its body says "not yet signed off"
>
> Question 1. Do all of these belong in the current release? Name any that do
> not, and I post a comment on each that says so.
>
> Question 2. The code already has something close to one of these: #45,
> `vouchers.ts:18` lets a guest buy a voucher. Does the product already do
> what any of these tickets asks? Name any it does, and I post a comment on
> each that says so.

With no repository to search, say so in the question. With nothing found,
say that.

A ticket named in either answer is an **exception**, and so is one whose
posted answer says it is outside the release or already built. It leaves
the run: ask nothing more about it, and keep its body. Post
`refine-scope`'s Left out comment on it, unless a comment already takes it
out, so the ticket reads Not ready and no later run asks again.

For every other ticket, the two answers are passed answers for `Scope
agreed` and `Not already built`. A stand-in who sends either
question to the scope owner leaves it as a question on each ticket.

Done when each ticket is an exception, or has an answer, given, posted or
sent, to each question that listed it.

## 4. Ask the shared questions

A set-level gap becomes a **shared question**, asked once for every ticket
it spans. So does a thing that two or more tickets displace. Ask them all in
one round, apart from a question that waits on another one's answer:

| Gap | Ask |
|---|---|
| Shared question | The question itself. When a ticket delegates it to the design gate, keeping it there is one of the answers |
| Term with two meanings | Which meaning holds, or which term |
| Overlapping tickets | Which ticket delivers the behaviour, or which rule holds |
| Dependency order, a cycle | Which dependency goes |
| Unstated dependency | Whether the one ticket waits on the other. A yes writes "Depends on <ref>" into its body. A no writes what the criterion relies on instead, so no later run asks again |
| A thing that several tickets displace | What happens to it, and which ticket does it |
| Dependency order, an open ticket outside the iteration | Nothing. Its line stays in the report: planning settles it |

Take the exceptions out of each gap first. A gap left with one ticket is
that ticket's own question, and waits for step 5. One question that several
gaps raise, such as a shared question whose term also has two names, is
asked once.

Name the tickets, quote the words from each, and propose one answer with
its reason. When a ticket in the iteration already states a rule for it,
propose that rule. When nothing in the tickets points to an answer, say the
proposal is your suggestion:

> Shared by #42 and #43: how long is an alert kept? #42 has "a defined
> retention window", #43 has "the design gate picks the period: 30 or 90
> days". Proposed: 90 days, my suggestion: the longer option gives a guest
> more time to see an alert.

When the answer leaves the question with one ticket's design gate, the
other tickets' bodies name that ticket as the one that decides it.

Each answer is a passed answer for every ticket the gap spans. A settled
ticket whose body the answer changes joins the run. One whose body already
states the answer stays out. A question sent to the scope owner reaches
every ticket the gap spans: a settled one joins the run for that question
alone.

An answer can add a dependency or drop one. When one was added, run
`Dependency order` again, and ask about a new cycle in another round. Then
order the tickets again: a ticket comes after the tickets it waits on.

Done when every shared question has an answer or goes to the scope owner,
and the tickets are in their new order.

## 5. Refine the tickets in groups

Take the tickets in step 4's order, in **groups** of up to five, so that a
ticket is in the same group as the tickets it waits on, or a later one. For
each group, invoke `refine-scope`'s `Refine the scope` with its tickets in
that order, and pass who answers, from step 2, and for each ticket:

- its passed answers: from posted comments and from steps 3 and 4;
- what step 3's search found it displaces, without the things step 4 asked
  about, or that nothing could be searched;
- each question sent to the scope owner that this ticket shares, with the
  proposal made and the other tickets it covers;
- the questions its comments already ask;
- for a settled ticket, that its marker matches.

That operation asks the group's own questions in rounds, checks and shows
the drafts together, gets an approval for each, and writes by state. Ask
those questions plain, with the readings the ticket suggests and no proposed
answer. A question that two drafts raise is asked once. Three things stay
unasked: a `Dependencies ready` gap, which the other ticket settles; a
`Scope refinement: required` gap, which the marker settles; and on a Started
ticket `Not already built`, and `Scope agreed` unless it has a `Release not
in doubt` gap. When a question goes out on a ticket that reads Ready now,
say with the draft that posting it makes the ticket Not ready until the
owner answers.

Write one ticket to its end, its marker or its questions posted, before the
next one. A draft the owner sends back is reworked and shown again alone.
Meanwhile write the approved ones, apart from a ticket that waits on the one
sent back. Finish the group before the next one starts: an interrupted run
then keeps every finished group.

When an answer in this step adds a dependency, run `Dependency order` again
before the next write, and ask about a new cycle as step 4 does. Then order
the tickets not yet written. A ticket that now waits on one in a later group
keeps its approval, is asked nothing more, and is written right after the
ticket it waits on.

What it leaves behind:

| Ticket | Written |
|---|---|
| Open or Planned, every question answered, its dependencies ready | The body and the marker |
| Open or Planned, every question answered, a dependency not ready | The body, and one comment that lists each answer the body does not hold, release and already-built included, in the `Already decided` format of [post-the-questions.md](post-the-questions.md#2-draft-one-comment-per-ticket), so the next run does not ask again. An answer an earlier comment lists is not posted again. No marker until the dependency is ready |
| Settled before, with only a question sent to the scope owner | One comment with that question. The body and the old marker stay |
| Open or Planned, a question still out | The body with the answers given, and one comment with every question still out, in the format of [post-the-questions.md](post-the-questions.md#2-draft-one-comment-per-ticket). No marker. Under the questions, the comment lists each answer given in this run that the body does not hold, release and already-built included, so the next run does not ask again |
| Started | One comment for the assignee with the change, if there is one, then `Refine the scope`'s offer of a follow-up ticket. One more comment for the scope owner when a question is still out. A change an earlier comment already gives the assignee is not posted again |

A write that fails goes into the report with its error, and the run goes on
to the next ticket. A **Hard stop** from the tracker skill ends the writes:
go to step 6.

Done when every ticket in the run is written, failed or stopped.

## 6. Print the final report

Run steps 2 to 4 of `SKILL.md` again: step 2 on each ticket this run wrote
to or commented on and each ticket that waits on one, steps 3 and 4 over
all of them. The table gains one last column, **This run**, with the first
outcome that holds:

| Outcome | When |
|---|---|
| Failed: `<error>` | A write failed or a Hard stop ended the writes |
| Left out: `<reason>` | An exception, with the scope owner's reason |
| Questions out: `<count>` | A question on the ticket has no answer yet, posted in this run or before. One the owner answered on another ticket does not count |
| Answered, waiting for the owner or a stand-in | The owner answered every question in comments, and neither was in the session |
| Waiting on `<ref>` | Every question on the ticket has its answer, and that dependency is not ready |
| Change posted | This run gave a Started ticket's assignee the change. Add the follow-up ticket's reference when one was filed |
| Change already posted | A Started ticket that step 1 left out, whose assignee has the change from an earlier run |
| Refined | This run posted the marker |
| - | Anything else: the run left the ticket alone |

An exception reads Not ready. Say in the report that an already-built one
can be closed, and that a ticket waiting on an exception stays Not ready
until the owner drops that dependency or brings the exception back.

Then list each question still out, once, with its tickets and the links to
the comments. Print the report in the session and post it nowhere. Close by
saying that the next refine run with the owner or a stand-in writes the
answers posted by then. With no recorded owner, add that `setup` records
one when asked.

Done when every listed ticket has a row with its outcome.
