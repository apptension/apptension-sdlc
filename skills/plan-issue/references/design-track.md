# The design track

Read when the design gate at step 5 picks the design track.

## The vehicle per mode

Run the vehicle for the mode `run-preflight` decided.

| Mode | Vehicle | Produces |
|---|---|---|
| Full | `superpowers:brainstorming`, then `superpowers:writing-plans` | On the architectural path, a spec in `docs/superpowers/specs/` and a plan in `docs/superpowers/plans/`, where those skills write them. A bounded task is approved in chat and writes neither |
| Reduced | The harness's own plan mode, per [reduced-mode.md](reduced-mode.md) | Whatever that harness does with a plan |

In full mode, `brainstorming`'s own questioning contract applies to its how
questions.

## Product decisions

A point about what the ticket delivers, its rules, terms, limits and what
the user sees, is a product decision, and the scope owner owns it. A how
point, about the stack, the files or the approach, stays with the dev.

Once the code is read, and before the first how question, invoke
`refine-scope`'s `Confirm product decisions`. It puts every product
decision the design needs on one slate: each question the design would ask
the human, and each choice it makes on a point the ticket leaves open or
hands to the dev. In full mode it runs after `brainstorming` explores the
project context and before its first clarifying question. The human
accepts the slate, sends it back to the scope owner, or goes through it one
decision at a time. A send back ends the run, as that operation says.

- On a ticket whose newest `**Scope refined**` comment matches its body,
  the body's product decisions are settled, and the slate leaves out every
  decision the body answers. The design asks how to build the change.
- A ticket that asks for something the vision rules out, as out of scope
  or against a principle, goes on the slate as a decision, quoting the
  vision line.
- A product decision the design finds after the slate goes through the
  operation before the plan is shown. A plan revision the human asks for
  is their decision, as the operation says.

## The contract

Under either vehicle, before the first edit:

1. Read the code the change touches before choosing an approach.
2. Produce a plan naming what changes, which files it touches, and how it
   gets verified. It carries the **Product decisions** list that `Confirm
   product decisions` returned, or says there are none.
3. Get the human's explicit approval of that plan. The approval asks no
   product question: every product decision is on the list before the plan
   is shown.
4. Write nothing before 3.

Done when the human has explicitly approved the plan.

## The design's working files

- Leave the spec and plan untracked, and skip brainstorming's and
  writing-plans' commit step. `implement-issue` checks the design working
  paths against `.gitignore` after it cuts the branch.
- End on the approved plan. When writing-plans offers its execution
  choice, leave it unasked: `implement-issue` asks it before its step 3.
