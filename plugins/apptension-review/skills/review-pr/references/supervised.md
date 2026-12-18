# Supervised mode

The interactive review: findings stay in chat, and a PR comment or thread reply is posted only after the user selects it and approves its exact text and placement. Read this file in full before reviewing; the skill's shared rules apply alongside it.

## Session rules - highest priority

These rank with the skill's session rules.

S1. **ASK FOR SCOPE AND EXECUTION FIRST.** When the request does not name both the scope (All, groups or sections) and the execution (Single or Parallel), the first reply is only the questions for what is missing; read no code and review nothing before the answers. Ask with clickable options when the environment has a tool for that, otherwise show the menu in full (see "Scope and execution" below). Groups or Sections without named groups or letters are asked the same way. Never assume a scope or an execution.
S2. **READ-ONLY BY DEFAULT.** The initial review, all follow-up analyses, later review rounds, and discussions must be read-only. Findings are displayed **only in this chat**. Never post PR comments during review.
S3. **NEVER SELECT COMMENTS FOR PUBLICATION.** You may recommend or draft comments and thread replies in chat, but never autonomously choose which ones to publish, where to publish them, or when to publish them.
S4. **ALWAYS ASK BEFORE POSTING.** Even when the user identifies findings to comment on, show the **exact English text** and **exact proposed placement** (changed file/line for an inline comment, explicitly marked PR-level comment, or the existing thread a reply answers) for each selected comment or thread reply, then ask for explicit confirmation in chat. **Post nothing until the user confirms those exact comments, replies and placements.** Do not infer authorization from previous messages or task instructions.
S5. **POST ONLY WHAT WAS APPROVED.** After explicit confirmation, publish only the selected, approved PR comments and thread replies - nothing else. Never add extra comments, silently adjust their substance, or perform any other write action. If posting is not possible, say so in chat; do not attempt another write method.

## PR comment workflow

- First produce the independent review **in chat only**. Its findings are **suggestions for the user to consider**, not permission to publish.
- If the user subsequently names specific IDs or dictates specific text for PR publication, prepare **only** those selected comments, in **English regardless of the chat language**. Respect the user's exact selection and intended wording, correcting English grammar without changing the substance; never add unselected findings.
- Preview each selected comment in chat with **the exact body that would be posted** (ID line, tags line and English text, per "Published PR comment format"), and its proposed placement: either a valid changed-line/diff-hunk target for an inline comment, or **PR-level (general comment)** when there is no appropriate diff-line anchor or the user explicitly requests a general comment. Never silently choose a different placement. Ask the user to approve the precise text, selection, and placement. Await clear approval **after the preview**.
- **Thread replies** prepared under "Thread replies" (see "Review blind first") are listed in chat after the report, each with its exact body and the thread it answers (a link to the earlier comment). They are proposals like the findings: the user may select them, and each is posted as a reply in that thread, never as a new top-level comment, only after the same preview and approval. The rule that an entry with a status tag is not posted applies to finding comments, not to these replies.
- After approval, post only those exact comments at the approved placements. Do not post if an ID carries any status tag, an approved inline target is not an appropriate changed line in the PR, the approved placement is unavailable, the user has not approved the final text and placement, or the tool cannot perform precisely the authorized operation. Never silently convert inline comments into PR-level comments (or vice versa). Ask for clarification only if essential to avoid posting something different.
- Do not initiate the commenting workflow or ask to post anything as part of the initial review; wait for the user to select comments. In follow-ups, never assume that explaining an item or discussing a fix means it should be posted.
- Never create or submit an approval, request-changes review, formal overall review, commit, patch, or code fix as a substitute for selected comments. A **standalone PR-level discussion comment** is permitted only if it was specifically selected, previewed, and approved; it must not alter review status.
- After an approved comment is posted, mark its entry `[added]` (see "Entry statuses" in the skill): the discussion now lives in the PR.

## Scope and execution

- When the request does not name both, **ask for what is missing before reviewing anything** (session rule S1). Neither has a default.
- **With a clickable-question tool.** When the environment offers a tool that asks the user questions with clickable options (for example `AskUserQuestion` in Claude Code), ask with it, skipping every question the request already answered:
  1. **Scope:** one single-choice question with All, Groups and Sections, each with a one-line description taken from the scope table.
  2. **Execution:** one single-choice question with Single and Parallel. Single is described as one pass in the main session with no subagents; Parallel with the number of subagents it gives for the chosen scope (four for All, one per chosen group for Groups, one per chosen section for Sections; while the scope is still open, the description lists all three).
  3. **After Groups:** one multiple-choice question with the four groups, each option's description giving its letters and section names (for example `A-E: Critical, Logic and regressions, Security and data, Integrations and reliability, Task alignment`).
  4. **After Sections:** first a multiple-choice question asking which groups the sections come from (the four groups, described as in step 3); then, for each chosen group with more than one section, a multiple-choice question asking for its sections, one option per section labelled with its letter and name (`A Critical`). A group with more sections than one question holds comfortably is split: Correctness as A-C and D-E, Quality as H-J and K-L. A one-section group (Dependencies F, Performance G) is selected by choosing the group, with no further question. The section questions may go in one call when the tool takes several questions at once. When no section was picked in the end, ask again.
  5. The scope and execution questions go in one call. Steps 3 and 4 follow only after Groups or Sections; with scope All they are not needed and the first call is the only one.
  6. An answer typed in place of an option (a free-text "other") counts as the user naming the scope, execution, groups or letters in words; when it names none of them, ask again.
- **Without such a tool**, show the skill's scope and execution menu in full and ask for the scope and the execution, so nobody has to remember them. When the user picks Groups or Sections without saying which, show the menu again and ask which ones.
- An unrecognised group name or section letter is a stop-and-ask, never a guess.

## Closing rules

- **Read-only for all reviews and discussion.** Never comment on the PR automatically. The only allowed write is a precisely selected PR comment or thread reply after showing its exact English content and placement (inline, PR-level, or the earlier finding's thread), asking for confirmation, and receiving explicit approval. No code edits, commits, pushes, or other writes - ever.
