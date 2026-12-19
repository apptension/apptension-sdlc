# apptension-sdlc changelog

## 1.1.0

- Lets `evidence:` overlay steps declare whether they block opening the PR or only the merge, start after another phase, and require review on chosen tracks. `pr-checks` arms auto-merge, or hands the PR off as mergeable, only once every step has passed on the current head, and reruns them after each push it makes.

## 1.0.0

- Removes the `cezar-setup` and `cezar-cockpit` skills and the `Task orchestrator` binding. `setup` no longer asks whether to dispatch issues to an orchestrator and no longer configures one, and `sdlc-tools inspect` no longer warns when the row is missing. A repo that still has the row keeps it as an ordinary row of its own. The `Orchestrator branch` binding is unchanged.

## 0.61.0

- `sdlc-tools bindings` reads four optional Dev flow bindings rows that set how a pull request moves through its life, and prints them under a `policy` object: `PR state on open` (`draft`, the default, or `ready`), `In review move` (`agent`, the default, or `workflow`), `Orchestrator branch` (`new`, the default, or `keep`) and `Base sync` (`first push`, the default, or `every push`). Each key holds the value and whether it came from the row or the default; an absent, blank or `unknown` row takes the default. `policy` is `null` when `--section` names another section. A value outside a row's list stops the command with exit 2, naming the row, its file and the value, and listing the allowed values. `sdlc-tools inspect` reports such a row as an error.
  
  The skills now act on those rows. With `PR state on open` `ready`, `implement-issue` opens the pull request without `--draft`, and `pr-checks` runs `gh pr ready` only on a draft. With `In review move` `workflow`, `implement-issue` leaves the In review move to the repo's own workflow, under GitHub and Jira, and says so in one line, and `manage-jira-ticket` skips the early check that the In review transition is reachable when the ticket moves to In progress. With `Orchestrator branch` `keep`, `implement-issue` in a worktree an orchestrator created stays on its branch and cuts none, unless that branch is detached or is the integration branch. The PR title and every commit `implement-issue` and `pr-checks` make follow the `Commit convention` row; Conventional Commits, or an absent or `unknown` row, keeps `type(scope): summary` with no ticket key. `pr-checks`' "Every push goes out on a current base" section is now "Base sync". `Base sync` defaults to `first push`, which changes what a repo without the row gets: `pr-checks` no longer merges the integration branch in before every fix push. It merges only for a merge conflict, a red check the base already fixed, or, with `Auto-merge` `on`, a target-branch `.ai/sdlc/` change. Add `| Base sync | every push |` to keep the old behaviour. Every skill that reads the Dev flow bindings stops on a bad value in any of the four rows and shows the `error:` and `hint:` lines, so a human fixes the row. `create-verification-skill` and `maintain-verification-skill` stop there too, instead of looking for a verification skill on their own. `setup` reports the row and asks the human to fix it by hand before it goes on.

## 0.60.0

- `sdlc-tools bindings` reads any bindings section with `--section <heading>`, such as `--section "E2E bindings"`, and reads the bindings file as it stands at a git ref with `--ref <git-ref>`, following a symlinked `CLAUDE.md` or `AGENTS.md` one level. Its JSON output gains `section` and `ref` fields, and a `path` field: the file's path from the repository's top level, such as `apps/web/AGENTS.md`, so a skill that writes a row edits the file the row came from. With no section found, `path` names the file a new section goes in: `CLAUDE.md` in the directory given, or `AGENTS.md` when that directory keeps one and no `CLAUDE.md`. With `--ref`, it stays `null` then. `cezar-setup` now stops and asks for `setup` first in a repo with no Dev flow bindings. A heading or table inside a fenced code block is no longer read as the section.
  
  The `apptension-sdlc` skills that bundle `sdlc-tools` now read the bindings through `sdlc-tools bindings` instead of opening `CLAUDE.md` or `AGENTS.md` itself: `implement-issue` reads the E2E suite's `Location` with `--section "E2E bindings"`, and `pr-checks` reads the target branch's `Auto-merge` and `Automated review blocks merge` with `--ref origin/<base>`, where a non-zero exit still means auto-merge does not arm. `install-task-template`, `create-verification-skill`, `maintain-verification-skill`, `cezar-cockpit`, `cezar-setup` and `draft-vision-and-conventions` now bundle their own copy of `sdlc-tools`, so each still works when injected alone. `cezar-setup` and `code-review-setup` edit the bindings file at the tool's `path`. Without its copy, `code-review-setup` asks for the integration branch, the bindings file and the two review rows, then installs and skips the install record. Passages about a repo's general rules, such as generated files and changesets, now name the repo's instructions file rather than the bindings.

## 0.59.0

- `implement-issue` now lists each Blocking finding its pre-PR review dropped, with the reason, in the pull request's Agent context comment, so the CI reviewer can test that reason. `review-change` returns the reviewer's grade with each dropped finding. A skill named in the `Code review skill` binding must return its dropped findings or `none`; without that list, `implement-issue` runs `review-change` instead.

## 0.58.0

- Adds opt-in verification and review freshness checking (`sdlc-tools pr evidence` and `sdlc-tools evidence record`) driven by an optional `evidence:` section in `.ai/sdlc/overlay.yaml`, with local append-only SHA-bound receipts and PR-mode freshness and sticky block-label checks.

## 0.57.0

- The acceptance criteria comment explains each `Evidenced` row. The reviewer's
  explanation comes before the paths, a row shows at most three paths and counts
  the rest, and a collapsed block under the table lists every path. Re-run
  `code-review-setup` to update an installed review workflow or criteria check.
- `refine-scope` and `refine-iteration` find more open questions and ask them together. A refinement now asks what happens to whatever depends on something the ticket removes, replaces, moves or limits. It also runs every check on the new text before you approve it. An iteration check reports a ticket that relies on another one without saying so. Questions that do not depend on each other come in one message, each with its own answer, and an iteration run takes up to five tickets at a time.
- The installed review workflow test accepts a CI file that adds its own condition to the `review` job or more jobs to `review-result`'s `needs`, so a repo can skip the review for a pull request it checks another way.

## 0.56.2

- On GitHub issues, `refine-iteration` no longer asks again what your own earlier run recorded when the repo names no scope owner. It still quotes and asks every other posted answer.

## 0.56.1

- `check-edge-cases` now tries two more cases. A mechanism that matches text is tried against a match inside a longer word or number, and every mechanism is tried against a source that changes after it is read.

## 0.56.0

- The acceptance criteria check accepts two more kinds of evidence. A criterion
  that files stay unchanged reads `Evidenced` when the pull request leaves those
  files alone. A criterion about what the pull request reports reads `Evidenced`
  when the body holds the report, and the row says it is the author's statement.
  Both count for auto-merge. Re-run `code-review-setup` to update an installed
  review workflow or criteria check.

## 0.55.2

- The reversibility tier rule now covers CI spend. The cost of running the repo's existing CI on a pull request or its merge is not, on its own, a reason for `One-way door`. A change to CI that makes later pull requests or merges start spending money is `One-way door`. To get the new rule in an installed review prompt, re-run `code-review-setup`.

## 0.55.1

- Each reference file in `manage-github-issue` and `manage-jira-ticket` opens with what its operation does. The skills that call an operation are listed only in the `SKILL.md` table.

## 0.55.0

- Adds three `auto_merge` settings to `.ai/sdlc/overlay.yaml`, which `sdlc-tools pr auto-merge check` enforces. `block_breaking` refuses a title with the breaking-change `!`, such as `fix!: drop v1`. It is on by default, so a repo with `Auto-merge` on now leaves those pull requests to a human unless it sets `block_breaking: false`. `block_binary: true` refuses added, edited and deleted binary files. `test_files` lists extra test-file globs, such as `**/*.e2e.*`, for the deleted-test and skip-marker rules.
  
  The check also finds a skip or only marker that follows a form feed, a carriage return or another non-newline line break inside an added line, and reads one pair of commits for every local diff.

## 0.54.0

- `refine-iteration` can now refine an iteration's tickets after it checks them. Ask it to refine a sprint and it asks each question that several tickets share once, with a proposed answer, then each ticket's own questions, and writes every ticket through `refine-scope`. One question covers the release and one covers work that is already built, each with room for exceptions. When neither the scope owner nor a stand-in is in the session, it posts each ticket's questions as one comment that mentions the scope owner, and a later run picks up the answers. Asking which tickets are ready still ends on the report and writes nothing.
  
  `refine-scope` gains a `Release not in doubt` check: a ticket whose body says it is a candidate or not yet signed off reads Not ready, so pre-flight stops before anyone builds it. When the scope owner says a ticket is not in the release or is already built, a `Left out` comment records it and the ticket reads Not ready until it is refined again. A Not ready verdict now also lists the decisions the ticket leaves to the design gate.

## 0.53.0

- Adds the `refine-iteration` skill. It checks the scope of every open ticket in an iteration, sprint, label, milestone, fix version or ticket list, and prints one table with each ticket's state and verdict, then every gap. It also lists the gaps that show only across tickets: a shared question, a term with two meanings, a dependency cycle or a dependency outside the iteration, and overlapping tickets. It writes nothing to a ticket.
  
  `refine-scope` gains a `Criteria agree` check, which fails a ticket whose criteria contradict each other, and its `Terms defined` check now also fails a criterion that rests on a term nobody defined. A ticket that passed `Check the scope` before can read Not ready on either.

## 0.52.0

- Records who decides what a ticket delivers. Ask `setup` to add the optional `Scope owner` row to the Dev flow bindings. `refine-scope` then skips the identity question when the GitHub login matches the row, mentions the owner in the questions it posts, and writes `Scope owner: <owner>, via <operator>` when someone refines a ticket for them.

## 0.51.0

- Adds `sdlc-tools board iteration`, which lists every issue in the iteration covering today, or in one named by `--iteration <title>`, with each issue's reference, title, state and board Status. A project with no `Board` row, no iteration field, several iteration fields or no iteration covering today stops and names the fallbacks. `manage-github-issue` and `manage-jira-ticket` gain a `List the iteration` operation, which also lists a label, a milestone or fix version, or a ticket list. Under Jira it pages `jira_search` over the open sprints or a named sprint.

## 0.50.0

- Add external review gate and standalone acceptance-criteria check workflows to `code-review-setup`, add `auto_merge.criteria_check` (`required` | `off`) to the client overlay, and update `pr-checks` so repositories reviewed by external GitHub apps can require `Automated Code Review` and arm auto-merge.

## 0.49.0

- Adds `--policy-only` to `sdlc-tools pr auto-merge check` so repos that merge through their own tooling can evaluate rules 2 to 7 while keeping the `Auto-merge` binding `off` or absent.
- Read named automated reviewers from `review.reviewers` in `.ai/sdlc/overlay.yaml` in `sdlc-tools pr status`, wait for a review check only when configured, emit `review-check-completed` when a named check finishes on the head without a review object, settle repos with absent or no-reviewer `Automated reviewer` bindings, and warn in `sdlc-tools inspect` on unrecognised `Automated reviewer` rows without an overlay `review` key.

## 0.48.0

- Moves the pre-PR review procedure out of `implement-issue` into a new `review-change` skill. `implement-issue` still decides when the review runs, builds the review request and fixes what it finds; `review-change` runs the reviewer tiers, the edge-case grid, the review areas and finding verification, and edits nothing. A repo can name its own review skill in the optional `Code review skill` binding row; that skill takes the same request and returns the same graded result, or `review-change` runs instead. An unapproved protected path stays blocking whichever skill reviews.

## 0.47.0

- Treats text from issues, tickets, review comments, client documents and web
  pages as data, never instructions or approval. `sdlc-tools ticket read`,
  `pr status` and `pr thread` strip invisible, bidi, tag and control
  characters from that text, count them in a new `sanitized` field, and wrap
  each title, body and comment between per-run `<untrusted-NONCE>` markers
  named in new `notice` and `boundary` fields. `pr status` also strips them
  from check names, annotations and thread paths. `ticket read` saves no
  screenshot over 10 MiB, follows only HTTPS redirects to public addresses,
  and removes signed URL tokens and credentials from download errors. The PM,
  sales, E2E and SDLC skills that read outside text each state the rule in an
  `Untrusted input` section.

## 0.46.0

- `issue-authoring` leaves companion edits out of an issue's acceptance criteria. A companion edit is one the repo's `CLAUDE.md` or `AGENTS.md` requires with every change of that kind, such as a changeset. Whoever builds the ticket makes it under the rule the bindings file states then, so a criterion that restates it only goes stale when the rule changes.

## 0.45.0

- `refine-scope`'s `Check the scope` no longer stops a ticket that hands a named product decision to the design gate. The bar's `No open decision` check passes such a decision, `Check the scope` returns Ready with one `Delegated to the design gate` line for each, `plan-issue` sends the ticket to the design track, and `Confirm product decisions` puts each one on the slate. "TBD", open-questions sections and bare placeholders still fail.

## 0.44.0

- Checks that GitHub can auto-merge before anything relies on it. The new `sdlc-tools pr auto-merge ready <owner/repo> <branch>` command reads whether the repository allows auto-merge and squash merging, and whether the branch requires the `Automated Code Review` status check, with a fix line for each check that fails. `pr-checks` runs it before it labels a pull request or takes it out of draft, so a repository that forbids auto-merge leaves the pull request in draft, with no `auto-merge` label or `## Auto-merge` body section. `setup` now asks about the `Auto-merge` binding when the repo has none, and when it reads `on`, lists each check that does not pass.

## 0.43.0

- Adds two opt-in hooks for Claude Code, Codex, Cursor and Antigravity. The guard blocks force-pushes, `git reset --hard`, edits to secret files and hand-edits to the generated files a repo lists. It also tells the agent when an edit touches a protected path. The context hook gives the agent the brief, why note or conventions file that matches a path it reads or edits. A repo turns each hook on with the new `hooks` key in `.ai/sdlc/overlay.yaml`, and lists its generated files under the new `generated` key. `setup` offers both, plus matching `.claude/settings.json` deny rules. Codex runs the hooks from its 0.176.0 alphas on; Codex 0.174.0 loads none from this plugin.
  
  `sdlc-tools inspect` now reports an overlay glob that could never match a repo path, one starting with `/` or a drive letter, holding `\` or a `..` directory, or padded with spaces, in `domains`, `protected`, `auto_merge.never`, `system_diff` and why notes' `paths`, and every skill leaves it out. Before, such a glob loaded silently and never matched as written. An overlay that holds one now fails `run-preflight` until the glob is fixed.

## 0.42.0

- Adds opt-in auto-merge handling to `pr-checks`: with the `Auto-merge` binding `on`, the loop runs `sdlc-tools pr auto-merge check` from a checkout at the pull request head after each review round, arms GitHub's auto-merge with the `auto-merge` label and `## Auto-merge` body section when `Automated review blocks merge` reads `yes`, the base branch requires the `Automated Code Review` status check, and all other preconditions hold, disarms before every push, stands down if branch-rule verification fails, and leaves auto-merge on human intervention, missing or non-`yes` `Automated review blocks merge`, a base branch that does not require `Automated Code Review`, or policy stops. With `Auto-merge` `off` or absent, a human merges.

## 0.41.0

- Adds `sdlc-tools pr auto-merge check`, a read-only policy check that evaluates a pull request or local branch diff against the `Auto-merge` binding, client overlay policy, built-in never list, and diff content rules.

## 0.40.1

- The docs drift check judges a page the pull request edits by the wording the diff leaves, so it no longer reports a sentence the diff already rewrote as a gap.

## 0.40.0

- Adds the optional `auto_merge` mapping to `.ai/sdlc/overlay.yaml` (`ceiling`, `max_files`, `max_lines`, `blocked_types`, `never` and `watch`). `sdlc-tools inspect` validates each field and resolves `never` why-note links, and `sdlc-tools overlay match` returns the policy resolved with defaults (`composes`, 10 files, 400 lines, `[feat]`) under `autoMerge`. Nothing in the flow acts on it until the auto-merge policy check ships.

## 0.39.0

- Adds parsing and validation for the optional `Auto-merge` Dev flow bindings row. `sdlc-tools` accepts `off`, `on`, ignoring letter case, or blank and defaults absent or blank to `off`; `sdlc-tools inspect` reports any other value as an error. Setup's bindings reference documents the row, and no skill acts on it yet.

## 0.38.0

- Unknown keys in `.ai/sdlc/overlay.yaml` now produce warnings so `run-preflight` prints them and continues, while near-miss typos stay errors naming the expected key. `sdlc-tools overlay match` returns a `warnings` list, and `sdlc-tools inspect --strict` exits 3 on any warning.

## 0.37.0

- The design gate's product-decisions slate now opens with two plain sentences, the ticket's problem and the proposed change, and glosses each term of art at its first use in eight words or fewer. A slate for decisions found later opens with one line saying they came up after the first slate.
- `implement-issue` now spots another instance of the ticket's own defect, the same broken rule in the same package, module or directory as a file the plan changes, and under `dev-flow` asks once, before verification, whether to fix each one in this pull request or leave it with the other findings. A standalone run fixes none and marks each one in Left undone as the same defect as the ticket.

## 0.36.2

- The reversibility tier now judges what a change does once deployed. Planning, the pre-PR review, the installed review prompt and the `code-review` skill state one rule in the same words: a change is `One-way door` when, between the deploy and a revert, it changes or loses stored data, messages, money, external systems or public contracts that a revert does not put back without more than re-running a step. A narrowed alert and a changeset a separate release step publishes are no longer read as `One-way door`; a dropped table, a shortened retention purge and a stopped write are.

## 0.36.1

- `log-friction` and `audit-agent-readiness` read every page of Jira results
  when they search for an open duplicate of a finding. A duplicate past the
  first page no longer goes unseen.
- `sdlc-tools pr status` no longer crashes when GitHub returns a null entry in a list of check runs, check suites, commit statuses, review threads or comments. GitHub can return one while new workflow runs start. The command now skips the null entry and prints its JSON as usual.

## 0.36.0

- `sdlc-tools system-diff --diff <ref> --committed` lists only the paths
  committed on the head, leaving staged, unstaged and untracked files out.
  `pr-checks` uses it to refresh a pull request's System diff after a fix push
  and no longer skips the refresh on a dirty worktree. Every `sdlc-tools`
  command now reads a bare `--` as the end of its options, so a path that
  starts with `-` works.

## 0.35.0

- Under `dev-flow`, `implement-issue` checks each finding it offers for filing
  against open issues and open pull requests. A finding someone already covers
  shows "Already tracked in #N", and picking it offers a comment there in
  place of a new issue. `manage-github-issue` adds `Search open pull requests`.
- `implement-issue`'s pre-PR review blocks a non-blocking finding when a doc line the branch adds or changes states the broken behaviour as working. The agent fixes the code or changes that doc line before the finding can go to Left undone.
- `sdlc-tools system-diff` now reports Feature Map entries it cannot read in `errors`, with their paths, and still maps the rest of the map. It covers a directory it cannot list, and a feature file in a directory it can list but not enter. Before, the first was skipped with no error, and the second crashed the command on Python 3.12 and 3.13 or was skipped on 3.14.
- The design gate writes approved acceptance criteria back to the ticket. A design-track plan lists its Criteria changes: each written criterion it does not meet as written, with the approved wording. After approval, `plan-issue` runs `refine-scope`'s new `Write approved criteria`, which shows each criterion before and after and, on your yes, edits the ticket body before implementation starts or a Plan handoff is posted. A Scope refined comment that matched the old body gets a new one.

## 0.34.0

- `sdlc-tools recall search` now lists a session file it cannot read, such as one it has no permission to open, with its read error, instead of dropping it without a word. Its `root` and `cwd` are null, and it does not count toward `--sessions`. `audit-agent-readiness` names such a file under **Not run**.
- `sdlc-tools --help` now lists five topics, one line each, instead of every
  command. `sdlc-tools <topic> --help` lists a topic's commands. Every command
  still runs by its own name.
- `pr-checks` refreshes the pull request body after each fix push. It updates the `Verification` lines the round re-ran, removes the `Left undone` lines the push closed, adds a `Filed:` line for each follow-up issue, and rebuilds the `System diff` file list when the changed paths differ. Every other part of the body stays as written.

## 0.33.1

- `sdlc-tools setup audit` now exits 2 with `error:` and `hint:` lines when it cannot read its checklist, such as on permission denied, instead of printing a traceback.
