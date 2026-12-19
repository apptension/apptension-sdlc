---
name: draft-vision-and-conventions
description: Use when a repo has no product vision file or no code conventions file. Drafts `VISION.md` from the human's answers or a brief, and `CONVENTIONS.md` from the code. Trigger on intent like "draft a vision for this repo", "write down our code conventions", or when the setup skill offers it for the `product-vision` or `code-conventions` gap. Safe to re-run, and an existing file is left as it is.
requires:
  - id: product-vision
    label: Product vision file
    area: foundation
    confirm: true
    detect:
      path: '{VISION,PRODUCT,docs/vision,docs/product}.md'
    intent: >-
      The repo has one file that says what the product is for, who uses
      it, the principles that decide trade-offs, and what is out of scope.
      Agents read it before planning a ticket, so a plan that drifts from
      the product's purpose, or builds something the team ruled out, is
      caught before any code is written rather than in review.
  - id: code-conventions
    label: Code conventions file
    area: foundation
    confirm: true
    detect:
      path: '{CONVENTIONS,STYLEGUIDE,STYLE_GUIDE,CODE_STYLE,DESIGN,docs/conventions,docs/style-guide}.md'
    intent: >-
      The repo has one file that says how code is written here: where
      shared components live, how things are named, the patterns each
      layer follows, and how tests are written. Agents read it before
      writing code, so a change reuses what the repo already has and
      matches its patterns, instead of adding a second way to do the
      same thing that a reviewer has to catch.
---

# Drafting the vision and conventions files

Two files that SDLC skills read before planning or writing code:

| File | Says | Drafted from |
|---|---|---|
| `VISION.md` | What the product is and why: purpose, users, principles, out of scope | The human's answers or a brief, never from code alone |
| `CONVENTIONS.md` | How code is written here | The code |

A run drafts whichever file is missing, or the one the caller names. Each
draft lands at the repo root, uncommitted, for a human to review and land
through the repo's own flow.

## Who invokes this

- **Setup**, for the `product-vision` or `code-conventions` gap. Setup
  composes the binding rows and lands the run, so this skill writes only
  the draft.
- **A human by name** ("draft a vision for this repo"). The skill then
  also writes the binding row, per [Recording the binding](#recording-the-binding).

## Check for an existing file first

Under setup, skip this check: setup's candidate pass has already decided
the file is missing, and a candidate the human rejected stays rejected.

Check `PRODUCT.md` and `DESIGN.md` first, by the table below: each
covers only part of what the draft holds. On a run by name, read the
`Product vision` and `Code conventions` rows through `sdlc-tools`, which
ships in `tools/sdlc-tools/` beside this `SKILL.md`. When that directory
is absent, **stop** and say `apptension-sdlc` has to be reinstalled,
because the install is broken.

```text
T=<the directory holding this SKILL.md>/tools/sdlc-tools
uv run --project "$T" sdlc-tools bindings
```

Exit 2 means a bindings row holds a value outside its list: **stop** and
show its `error:` and `hint:` lines, so the human fixes the row.

Any other file the binding row names, one at a path the matching `requires:` entry
above probes, or a heading in `AGENTS.md` or
`CLAUDE.md` that reads as the product's purpose or as coding
conventions, makes that draft a no-op. Ask the human to confirm a
heading before counting it, and record it as `<file>#<Heading>`. Report
its path, record its binding row per
[Recording the binding](#recording-the-binding) (after the `PRODUCT.md`
confirmation where that applies), and stop. The repo's file is the
repo's, so this skill leaves it as it is and drafts no second one beside
it. Recording the row stops `plan-issue` reporting a missing file for a
repo that has one.

The two Impeccable files:

| File | Covers | Effect on the draft |
|---|---|---|
| `PRODUCT.md` | Product context | A no-op once the human confirms it states the product's purpose and its users. Otherwise draft `VISION.md`, which links `PRODUCT.md` |
| `DESIGN.md` | The visual system only | Never a no-op on its own. Draft `CONVENTIONS.md`, which links `DESIGN.md` from its UI section |

## The reader block

Each draft opens with a short block, before any other section, for a
reader who has never seen the file:

- What the file is for.
- Who reads it and when: agents before planning a ticket (vision) or
  before writing code (conventions), and humans reviewing either.
- How it pairs with the other file: `VISION.md` is the what and why,
  `CONVENTIONS.md` is the how. Link the other file when it exists.
- When `PRODUCT.md` or `DESIGN.md` exists (Impeccable's product context
  and visual system), link it and say what it covers. Repeat none of its
  content.
- What keeps the file current: the vision changes when the product's
  purpose, users or scope change; the conventions change when a pattern
  or a shared location changes.

## Draft the conventions

1. **Read the code.** For each language or layer the repo has (frontend,
   backend, infrastructure, scripts), find:
   - where shared components, utilities and types live;
   - naming: files, modules, components, functions, test files;
   - the patterns each layer follows (data fetching, state, errors,
     validation, API handlers, migrations), each with one real file as
     its example;
   - how tests are written: runner, location, fixtures, what a typical
     test covers;
   - the linter and formatter configs. Point at the config path; a rule
     the tool enforces is the tool's, so the draft names the config and
     leaves the rule there.

   The step is done when every section cites a path in the repo. A
   pattern with no file behind it is a guess and stays out.
2. **Compose.** The reader block, then one section per language or layer,
   then this rule, worded for the repo:

   > Build only what the ticket asks. Before adding a component, helper
   > or dependency, look for one the repo already has and reuse it.

   When the file would run past about 300 lines, split it: each language
   goes to `docs/conventions/<language>.md` with its own reader block,
   and `CONVENTIONS.md` keeps the reader block, the rule above, and a
   table naming where each part lives:

   | Read when you touch | File |
   |---|---|
   | `apps/web/**`, `*.tsx` | `docs/conventions/typescript.md` |

3. **The gate.** Show the draft in full with its target paths. Nothing is
   written until the human approves.

## Draft the vision

1. **Gather the answers.** When the human gives a brief (a pitch, a
   ticket, a client document), read it and ask only what it leaves open.
   Otherwise ask four questions, one at a time:
   - What is the product for: the problem it solves and for whom?
   - Who are its users, and what does each kind of user come to do?
   - Which principles decide a trade-off? (For example: "accessible
     before clever", "the admin always has the final say".)
   - What is out of scope, even if someone asks for it?

   The code shows what was built, never why or what was ruled out, so it
   can fill in vocabulary and screen names but answers none of the four.
   The step is done when each section has the human's answer or the
   brief's words behind it.
2. **Compose.** The reader block, then `## Purpose`, `## Users`,
   `## Principles`, `## Out of scope`, in the human's words, tightened
   but not embellished.
3. **The gate.** Show the draft in full. Nothing is written until the
   human approves.

## Writing and checking

1. **Write** the approved draft and leave the file as a working-tree
   change only. The human stages and commits it.
2. **Read it back.** The written file opens with the reader block, carries
   every section the gate showed, and every link in it resolves to a file
   in the repo. A mismatch is a failed draft to fix before reporting.

## Recording the binding

Under setup, skip this section. Setup composes the rows.

On a run by name, write the row into the `### Dev flow bindings` table of
`CLAUDE.md`, or `AGENTS.md` when the repo has that file and no
`CLAUDE.md`, after the gate's approval (a no-op on a found file needs no
gate):

| Binding | Value |
|---|---|
| Product vision | `VISION.md` |
| Code conventions | `CONVENTIONS.md`, `docs/conventions/typescript.md` |

A value is one or more backticked repo-relative paths, comma separated.
A section of `AGENTS.md` or `CLAUDE.md` is written `<file>#<Heading>`. Update an
existing row's value in place, matched by its label. A repo with no
bindings section gets no new one. Report the row to add and suggest the
`setup` skill.

## Report

The paths written, uncommitted, and the binding row written or the one
to add. Name what the human should check first: the vision's out-of-scope
list, or the conventions' cited example files.
