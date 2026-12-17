# Route a product question

Read when [Confirm product decisions](decisions.md) classifies a decision
at its step 1, goes through its slate one decision at a time, or sends
decisions back. The person running the session answers, or speaks for the
scope owner. The run shape is `dev-flow` or standalone.

## 1. Classify the question

A product question changes what the ticket delivers: a rule, a term, a
limit, or what the user sees. A how question changes only what the dev
owns: the stack, the files, the approach, the data model. Ask what would
differ for the user if the answer flipped. Nothing: it is a how question,
and the caller asks it as it would have.

A question with both parts splits. The how part goes back to the caller.
The product part runs through the steps below.

Done when every part is a product question or a how question.

## 2. Check the body

Find the newest `**Scope refined**` comment and compare its hash with the
body as read, per [marker.md](marker.md). A match makes the body's product
decisions settled: when the body answers the question, take the answer from
the body, ask nobody, and hand it back as settled. A product question the
body does not answer goes on.

Without a matching marker the body settles nothing. Read it for an answer
anyway: when it states one, say so wherever the question is asked.

Done when the body answered the question, or the question goes on.

## 3. Ask the human

Ask one product question at a time, and wait for each answer. Name what the
ticket leaves open, quote the words, and offer the readings: the proposal
and the alternative the slate gave it, and any other the ticket suggests.
Give each Agent context claim line the slate gave the decision with it:

> Terms defined: "venue" and "partner" both appear, and the partner page is
> the venue's page. Can a user follow a venue that is not a partner, or are
> they one thing?
>
> Decide now, or send it back to the scope owner? (decide / send back)

Done when the human has picked.

## 4. Decide now

Take the human's answer. Record it as one line in the plan's **Product
decisions** list: `<question> → <answer>`. Hand the answer back to the
caller, which designs on it. `implement-issue` lists every line in the pull
request's `Product decisions` row, so the scope owner sees each one in
review.

Done when the answer is on the list and with the caller.

## 5. Send back

1. Post one comment through the tracker skill's `Post a comment`. It stays
   fully visible, with no `<details>` block. It holds every question being
   sent back with the readings offered, and every other question on the
   slate left undecided, each on its own line, with each Agent context
   claim line the slate gave it, so the scope owner sees what the code
   does. It also lists every product question the human already decided
   in this run, each with its answer and its claim lines, because the run
   ends with no plan and the answers would otherwise be lost. The scope owner confirms each one into the body. It
   [mentions the scope owner](marker.md#mention-the-owner) as the one who
   answers.
2. Under `dev-flow`, `plan-issue` assigned the dev and moved the card to
   `In progress`. Invoke the tracker skill's `Unassign me`.
3. Invoke the tracker skill's `Move the ticket` to `Backlog`. On GitHub,
   use `sdlc-tools board move <ref> backlog`, not `gh project item-edit`.
   A standalone `plan-issue` run assigned nobody, so it skips step 2 and
   still moves the card, because a card in `Ready` says an open question is
   not there.
4. End the run: cut no branch, make no commit, write no plan, and leave
   `implement-issue` unstarted. A stop at step 2 or 3 is reported, and the
   run still ends.
5. Tell the human where the questions went, with the comment's URL. The
   scope owner answers them, or runs `Refine the scope` on the ticket. The
   next run starts at pre-flight, whose `Check the scope` reads each
   unanswered question as a gap until the body reflects it.

Done when the comment is posted, the unassign and the move have run or
reported, and the run has ended.
