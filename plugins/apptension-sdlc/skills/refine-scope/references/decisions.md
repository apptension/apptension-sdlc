# Confirm product decisions

Read when `plan-issue`'s design track has read the code the change touches,
before its first how question and before it shows a design or plan, and
again when the design finds a product decision later. The person running
the session answers, or speaks for the scope owner. The caller passes the
ticket it read and the run shape: `dev-flow` or standalone.

The **slate** is one message that puts every product decision the design
needs in front of the human, each with a proposed answer, so the human can
take the proposals as a whole.

## 1. Collect the decisions

A design meets a product decision in three ways:

- a question it would ask the human;
- a choice it makes on a point the ticket leaves open or hands to the dev,
  such as "Define when cleanup runs". The choice counts however sure the
  agent is of its answer;
- a [delegated decision](the-bar.md#decisions-delegated-to-the-design-gate):
  one the body hands to the design gate, which `Check the scope` listed
  with its Ready verdict. Each one goes on the slate, even under a matching
  marker, because the body names it without answering it.

Classify each by [route.md step 1](route.md#1-classify-the-question). A how
part goes back to the caller, which settles it as it would have. Check each
product decision against the body by
[route.md step 2](route.md#2-check-the-body). A decision the body settles
under a matching marker stays off the slate and goes back to the caller as
settled, with any Agent context claim line it rests on, which the caller
puts in the plan.

Phrase every other decision as a question, and give it:

- the ticket's words that leave it open, quoted, or "the ticket does not
  say";
- the proposed answer: the one the body states, saying it comes from the
  body, or the agent's own. For a delegated decision with listed options,
  the option the design recommends;
- the main alternative: for a delegated decision, the strongest other
  listed option;
- each Agent context claim the caller found false or unverified that the
  decision rests on: the claim quoted, then what the code does with its
  path and any history the caller found, or why the code cannot settle it.
  A decision that rests on no such claim has no such line.

Done when every product decision the design needs is on the slate or
settled. An empty slate hands back "none": nothing is shown, and the plan
says it has no product decisions.

## 2. Show the slate

Show every decision in one message. The human decides from this message
alone, so it reads cold:

- **Open with the problem.** Two plain sentences come first: the problem
  the ticket solves, then the change the design proposes. Write both in
  the words a user of the product would use.
- **Then the refinement date.** On a ticket whose newest
  `**Scope refined**` comment matches its body, the next line gives the
  refinement's date and says the body leaves these points open.
- **Gloss each term of art at its first use**, in eight words or fewer.
  A term of art is the process's or the codebase's own vocabulary, such
  as *design gate*, *binding* or a skill's internal name. A standard
  technical term needs no gloss.

Then number the decisions and ask, as in this example from an imagined
branch-report app:

> Old branches pile up in the report, and nobody can tell which are safe
> to delete. The change adds a cleanup that deletes merged branches after
> a retention period (days a merged branch is kept).
>
> 1. Does the cleanup run when retention is set to 0? The ticket says
>    "Define when cleanup runs". Proposed: no, 0 keeps everything.
>    Alternative: yes, it runs at every setting.
> 2. What does a kept branch show in the list? The ticket says "report
>    retained branches". Proposed: a one-line reason on its row.
>    Alternative: a count in the list header.
> 3. Does the report group branches by owner or by repository? The ticket
>    does not say. Proposed: by repository. Alternative: by owner. The
>    Agent context says "a branch has exactly one owner", but
>    `Branch.owners` in `models/branch.py` holds several, so grouping by
>    owner repeats a branch under each owner.
>
> Accept all, send them back to the scope owner, or go through them one at
> a time? (accept / send back / go through)

Done when the human has picked, or answered in their own words.

## 3. Act on the pick

| Pick | Do |
|---|---|
| Accept all | Record each decision as one line in the plan's **Product decisions** list: `<question> → <proposed answer>`. Hand the list to the caller |
| Send back | Run [route.md step 5](route.md#5-send-back) a single time. Its one comment holds every decision on the slate, with each proposal and its alternative as the readings offered and each Agent context claim line the decision carries, and the run ends |
| Go through them | Run [route.md steps 3 and 4](route.md#3-ask-the-human) for each decision, in slate order. The first decision the human sends back runs [route.md step 5](route.md#5-send-back) once, for that decision and every one not yet decided, and the run ends |

An answer in the human's own words picks line by line. A line they change
takes their answer, and a line they leave takes the proposal. A line they
want the scope owner to answer runs route.md step 5, which carries every
line already decided.

Done when every decision on the slate is on the list, or the run has ended
on a send back.

## 4. After the slate

The design keeps moving after the slate, and two things can add a line:

- **A revision is the human's decision.** A plan revision the human asks
  for that changes or adds a product decision puts their answer on the
  list, marked as theirs: `<question> → <answer> (revision)`. No slate
  runs for it. A revision that asks for the scope owner's answer runs
  route.md step 5 for that decision.
- **A late decision gets its own slate.** A product decision the design
  finds after the slate, without the human naming it, runs steps 1 to 3
  for the new decisions only, before the plan or design is shown. The
  human read the problem on the first slate, so the late slate opens
  with one line saying these decisions came up after it, in place of the
  two sentences and the refinement date. A term of art no earlier slate
  in the run glossed gets its gloss.

Done when the plan the human approves carries a line for every product
decision the design made.
