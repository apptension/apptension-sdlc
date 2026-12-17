# The design track

Read when the design gate at step 5 picks the design track.

## The contract

Before the first edit:

1. Read the code the change touches before choosing an approach, and
   check the Agent context's code claims against it (see
   [Agent context claims](#agent-context-claims)).
2. Put every product decision on the slate before asking how-questions
   (see [Product decisions](#product-decisions)).
3. Ask clarifying how-questions as needed, then produce a plan naming what
   changes, which files it touches, and how it gets verified. It names
   each mechanism the change adds or alters with its cases along the axes
   `check-edge-cases` lists. It carries the **Product decisions** list
   that `Confirm product decisions` returned, or says there are none. It
   states the reversibility tier, and for a `One-way door` ticket it
   carries [the rollback plan](#the-rollback-plan). It
   names each false or unverified Agent context claim that no decision on
   the slate rests on, or says there are none. It carries the **Criteria
   changes** list: each written acceptance criterion the plan does not
   meet as written, quoted, with the wording the plan meets, or marked
   dropped, plus each criterion the plan adds; or says there are none.
4. Get the human's explicit approval of that plan. The approval asks no
   product question: every product decision is on the list before the plan
   is shown.
5. Write no repository code before step 4.

## How to run the gate

Use whichever planning mechanism this session offers:

| Session capability | How to run |
|---|---|
| A design or planning skill is in the session | Follow it, keeping the product-decisions slate and stopping rules below |
| The harness offers an approval-gated plan mode (such as `EnterPlanMode` and `ExitPlanMode`, or asking the human to switch to plan mode) | Use plan mode so the harness enforces step 5 |
| No plan-mode tool, and the session offers a question or approval tool | Present the plan through that tool and get explicit approval there before editing |
| Neither | Follow the contract in chat by discipline and hold edits until explicit approval |

A plan or to-do tool that does not gate approval leaves step 4 open: use
it to show progress and still get explicit approval.

## Agent context claims

Read every Agent context comment the ticket read returned. A **claim** is a
statement in one about how the current code behaves: a rule, a limit, a
count, what a function does. A ticket with no Agent context comment, or one
that makes no claim, skips this section. Claims in the ticket body stay
with `refine-scope`.

Check each claim against the code. Start at the function or file the
comment points to. With no pointer, or a pointer that no longer resolves,
find the code that enforces the rule. A claim the comment marks
`(unverified)` gets the same check. Each claim ends in one state:

| State | When | The design |
|---|---|---|
| Holds | The code does what the claim says | Builds on it |
| False | The code does something else | Builds on what the code does |
| Unverified | The code cannot settle it: production data, an external service, configuration outside the repository | Records why |

For a false claim, read the comment's `Code as of <sha>` line. When the SHA
resolves after `git fetch origin` (`git cat-file -e <sha>^{commit}`), read
the claim's paths at that commit, then say what that commit shows:

| At that commit | Say |
|---|---|
| The claim held, and the commit is an ancestor of `HEAD` (`git merge-base --is-ancestor <sha> HEAD`) | "held at `<sha>`; commits since that touched its paths: `<commits>`", from `git log --oneline <sha>..HEAD -- <paths>` |
| The claim held, on a branch `HEAD` does not contain | "held at `<sha>` on `<branch>`, which `HEAD` does not contain" |
| The claim did not hold | "did not hold at `<sha>`", adding "; the author's tree had uncommitted changes" when the line says `(uncommitted changes)` |

A comment with no such line, a SHA that does not resolve, or `no checkout`
leaves the false claim without that history.

Every false or unverified claim a product decision rests on goes to
`Confirm product decisions` with that decision: the claim quoted, then what
the code does with its path, its history when it has one, or why the code
cannot settle it. A false or unverified claim that no decision on the slate
rests on goes in the plan, in the same form. That covers a claim under a
decision the body settles under a matching `**Scope refined**` comment: the
plan names that decision beside the claim, and a revision that asks for the
scope owner's answer sends the decision back, as `Confirm product decisions`
says.

Done when every claim in every Agent context comment has a state, and every
false or unverified claim is with a decision or in the plan.

## Product decisions

A point about what the ticket delivers, its rules, terms, limits and what
the user sees, is a product decision, and the scope owner owns it. A how
point, about the stack, the files or the approach, stays with the dev.

Once the code is read and the Agent context claims checked, and before the
first how question, invoke `refine-scope`'s `Confirm product decisions`,
passing each false or unverified claim with the decision it affects and
each `Delegated to the design gate` line `run-preflight` handed back. It puts every product
decision the design needs on one slate: each question the design would ask
the human, and each choice it makes on a point the ticket leaves open or
hands to the dev. The human accepts the slate, sends it back to the scope
owner, or goes through it one decision at a time. A send back ends the run,
as that operation says.

- On a ticket whose newest `**Scope refined**` comment matches its body,
  the body's product decisions are settled, and the slate leaves out every
  decision the body answers. The design asks how to build the change.
- A ticket that asks for something the vision rules out, as out of scope
  or against a principle, goes on the slate as a decision, quoting the
  vision line.
- A product decision the design finds after the slate goes through the
  operation before the plan is shown. A plan revision the human asks for
  is their decision, as the operation says.

Done when the human has explicitly approved the plan.

## The rollback plan

A `One-way door` plan carries a **Rollback plan** with four parts, each
filled from the code the change touches:

| Part | Holds |
|---|---|
| Undo | The steps or commands that take the system back after merge, in order: the down migration, the restore, the flag to turn off. Reverting the merge commit is one step among them, never the whole plan |
| Cannot be undone | What stays changed after the undo: rows written or deleted, messages sent, money moved, identifiers handed out. "Nothing" only when the undo restores all of it |
| Signal | What a person or a monitor sees that says roll back: an error rate, a failed job, a count that does not reconcile |
| Who acts | Who runs the undo, and who has to be told |

A part the code cannot answer is a question for the human before the plan
is shown. The human approves the rollback plan with the rest of the plan.

Done when all four parts are filled.

## Working files and stopping point

- When a planning skill writes a spec or plan file, write it under the
  repo's untracked `Specs and plans` binding paths (or `docs/specs/` and
  `docs/plans/` when that row is absent or `unknown`, or any path already
  ignored by `.gitignore`), and leave it untracked and uncommitted,
  skipping any commit step the skill proposes. When `Specs and plans`
  marks its paths as tracked, write no files during planning and keep the
  approved plan in the session or Plan handoff comment so the working tree
  stays clean before a branch exists. `run-preflight` exempts untracked
  files under those untracked `Specs and plans` paths (or `docs/specs/`
  and `docs/plans/` when that row is absent or `unknown`), and
  `implement-issue` checks them against `.gitignore` after it cuts the
  branch.
- End on the approved plan. Do not ask how to execute the plan (such as
  subagent vs inline) or start implementing during planning, even when a
  planning skill offers an execution choice: execution choices belong to
  `implement-issue`'s `The execution method`.
