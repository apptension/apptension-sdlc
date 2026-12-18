# Post the questions

Read when the operator is neither the scope owner nor a stand-in. The run
asks the operator no product question. It posts each ticket's questions for
the scope owner, and writes no body, no marker and no follow-up ticket.

## 1. Collect each ticket's questions

For each ticket to refine, and each settled ticket that shares an
unanswered question:

- each gap and each delegated decision, as one product question. Two gaps
  are none: `Dependencies ready`, which the other ticket settles, and
  `Scope refinement: required`, which the marker settles;
- for a ticket to refine that is not Started, `Scope agreed` and `Not
  already built`. Search the product's repository when the session runs in
  it, and say what you found, or that you could not search. A Started
  ticket with a `Release not in doubt` gap gets `Scope agreed` too;
- for a ticket to refine, `Technical choices cited`, when a criterion names
  a technical choice;
- for a ticket to refine, each `Displaced behaviour` gap. Run its search
  with the one for `Not already built`, and read the results across the
  tickets, as [step 3](refine-the-tickets.md#3-ask-the-two-iteration-questions)
  of a run with the owner does;
- each set-level gap that spans it, and each thing it displaces together with
  another ticket, as the table in
  [refine-the-tickets.md](refine-the-tickets.md#4-ask-the-shared-questions)
  turns it into a question.

A question that several of these raise goes in once. Take out each question
a comment on that ticket already asks, and each one that
[answers already posted](refine-the-tickets.md#answers-already-posted)
settles without asking. An answer that table says to ask about stays a
question, with the comment quoted. A ticket whose posted answer puts it
outside the release, or calls it already built, gets no question: it is an
exception. A ticket whose questions are all answered is **answered, waiting
for the owner or a stand-in**: one of them has to approve the new body.

Done when every ticket has its list of questions to post, or none.

## 2. Draft one comment per ticket

Draft one comment for each ticket with a question to post. It stays fully
visible, with no `<details>` block, and mentions the scope owner as
`refine-scope`'s `Mention the owner` says:

> @octocat, these need your answer before this ticket's scope is settled.
>
> 1. Does this ticket belong in the current release?
> 2. Does the product already do this? A search of the code found nothing
>    like it.
> 3. "A defined retention window" names no window. How long is an alert
>    kept? Proposed: 90 days, a suggestion. #43 has the same question, and
>    one answer, on either ticket, covers both.
>
> Reply here with the number and your answer. The answers go into the ticket
> the next time you, or someone who speaks for you, refines it.

When the run holds answers the ticket's body does not, as
[refine-the-tickets.md](refine-the-tickets.md#5-refine-the-tickets-in-groups) says,
they follow under the questions:

> Already decided by octocat, via hubot:
> - In the current release: yes
> - Already built: no

Numbers go on from the last question an earlier comment on the ticket
asked, so that "1" names one question. A shared question stands in full on every ticket it covers, with its
proposed answer and the other tickets named. A ticket's own question
carries no proposal.

Done when every ticket with a question to post has one draft.

## 3. Get one approval, then post

With no draft, say that nothing is left to post, and go on. Otherwise show
the operator every draft in one message. Say which tickets read Ready
now: an unanswered question on a ticket makes it Not ready, so nobody can
start it until the owner answers. Ask once:

> Post these <count> comments? (yes / no, or name the tickets to leave out)

On yes, take the comments one at a time. Read the ticket again through the
tracker skill's `Read the ticket` first, and take out each question that
someone asked or the owner answered since step 1. Post what is left through
`Post a comment`, or nothing when no question is left. A post that
fails goes into the report with its error, and the rest go on. A **Hard
stop** ends the posting. On no, post nothing.

Done when each approved comment is posted or its failure is kept for the
report.
