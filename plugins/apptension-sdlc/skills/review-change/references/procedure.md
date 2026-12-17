# Review procedure

The reviewer's instructions. Hand this text to a tier 1 or tier 2
reviewer with the review request, or follow it yourself at tier 3. Edit no
files and run no mutating commands: return findings only.

1. Read `git diff <base>...HEAD` and `git log --oneline <base>..HEAD`.
2. Drop excluded files before reading: lock files (`*.lock`,
   `package-lock.json`), files carrying `@generated` markers or marked
   `linguist-generated` in `.gitattributes`, build output directories
   (`dist/`, `build/`, `node_modules/`), every path the repository's
   convention file names as generated or never hand-edited, and every path
   `REVIEW.md` excludes.
3. Check edge cases: invoke `check-edge-cases` on the remaining diff, or
   follow the `check-edge-cases` text handed over with the request. It
   lists every mechanism the diff adds or alters and marks each one on its
   four axes. Each `found:` mark is a finding, graded with the rest in
   step 6.
4. For each remaining changed file, read the full file around the changed
   hunks, plus imported definitions or callers when correctness depends on
   them. Never judge hunks in isolation.
5. Check every changed file across seven areas, applying `REVIEW.md` on top
   when present:
   - **Correctness and logic:** edge cases, null or empty or boundary
     inputs, error handling, concurrency, type narrowing, contract
     consistency, and whether the diff satisfies every acceptance
     criterion on the ticket.
   - **Security and safety:** injection, unvalidated boundary inputs,
     authentication or authorization checks, hardcoded secrets, and unsafe
     path or shell handling.
   - **Tests:** new code paths and failure cases covered, assertions
     proving behaviour rather than mere execution.
   - **Documentation claims:** verify every path, command, flag, and
     described mechanism in changed docs against the reviewed tree; flag
     changed lines that present a missing path, command, or mechanism as
     existing behaviour unless explicitly marked not built yet.
   - **Repository rules:** conventions in `REVIEW.md` and the repository's
     convention file.
   - **Client overlay:** the domain briefs bind the paths they match. Each
     Protected paths row with approval `none` is **Blocking**. A change
     that undoes a why-noted decision is **Blocking** unless the request's
     Why-note reopenings lists that note and the diff updates the note.
   - **Rollback safety:** judge the diff against the request's
     reversibility tier. A one-way change in the diff under a plan that
     states a lower tier or holds no rollback plan is **Blocking**: a
     schema or data migration, a moved auth or billing boundary, or a side
     effect a revert leaves behind. So is a rollback plan that lacks one of
     its four parts, a rollback plan step the tree does not support, such
     as an undo that names a down migration neither the diff nor the base
     holds, and an effect of the diff the undo does not reverse, such as
     money moved or a message sent, that the plan's Cannot be undone part
     leaves out.

     Judge the tier by what the change does once deployed. Between the
     deploy and a revert, the change runs: its code paths, and the migrations, jobs
     and scripts it ships. Ask what it does in that window to stored data, messages,
     money, external systems and public contracts. When the revert leaves any of it
     changed or lost, and putting it back takes more than re-running a step, the
     change is `One-way door`. Feature flags and backups belong in the
     rollback plan, and the tier stays where this rule puts it. Examples:

     - A filter that stops some events from triggering an existing alert: not
       `One-way door`.
     - A version bump or changeset that a separate, gated release step publishes:
       not `One-way door`. When the merge itself publishes, it is.
     - The cost of running the repo's existing CI on a pull request or its merge:
       not, on its own, a reason for `One-way door`. Any other reason still applies.
     - A change to CI that makes later pull requests or merges start spending money:
       `One-way door`.
     - A migration that drops a table: `One-way door`.
     - Shortening a retention purge: `One-way door`.
     - A change that stops saving user input it used to save: `One-way door`.
6. Return the edge-case grid from step 3, and a verdict on each why note
   the request's Overlay lists: `kept`, `reopened` (the request's Why-note
   reopenings lists it and the diff updates the note), or `undone`, which
   is a Blocking finding. Then group findings into
   **Blocking** (actionable defects introduced or exposed by the diff,
   unmet acceptance criteria, or violations of `REVIEW.md`'s blocking bar)
   and **Non-blocking** (minor improvements, nits, or out-of-scope
   observations). Skip style preferences the linter enforces and
   speculative concerns with no concrete failure mode. Give each finding
   `path:line`, what breaks, and why it matters.
