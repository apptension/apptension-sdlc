# Move the ticket

Move the ticket to `In progress`, `Ready`, `In review` or `Backlog`.

The stage is `In progress`, `In review`, `Ready` or `Backlog`. `Tracker
statuses` decides the move.

1. Read the stage's status from the ticket's project's set in
   `Tracker statuses`. `none`: skip the move
   with no comment. Absent or `unknown`: stop for `In progress` and
   `In review`; for `Ready`, see
   [moving to Ready](site-and-transitions.md#moving-to-ready); for
   `Backlog`, skip the move with no comment.
2. `In progress` only: [Assign to me](assign-to-me.md) runs first, and its
   site check has passed, before this transition.
3. Run the
   [collision check](site-and-transitions.md#checking-for-a-transition-name-collision)
   against this stage. Its `jira_describe_project` call runs once per
   project per session, before the first transition in that project. Transition-name collision: stop
   before transitioning.
4. Transition, passing the recorded status verbatim:

       jira_transition(issueKey: "<key>", transition: "<the recorded status>")

5. Before the first transition in this session, echo what was passed:

   > `In progress` → status `In Progress`.

6. Check the returned `status` against the recorded one, per
   [resolving a Jira transition](site-and-transitions.md#resolving-a-jira-transition).
   Matching, a no-op included: continue. Anything else stops.
7. `In progress` only, with `policy.inReviewMove` reading `agent`: resolve
   the recorded `In review` against the transitions the response lists, per
   [validating In review early](site-and-transitions.md#validating-in-review-early).
   Clean: say nothing.
8. `In progress` only: put the ticket in the active sprint, so sprint
   reports count the work in the sprint it started in. A ticket the read
   showed with a `sprint` keeps it, because a human planned it there. With
   no `sprint`:

       jira_update_issue(issueKey: "<key>", sprint: "current")

   The server resolves `current` against the project's sprint boards. A
   refusal (no sprint board, no active sprint, several active sprints) is
   never a stop. Say it once per session and continue:

   > <key> got no sprint: <the message the server returned>.

Done when the returned status matched, and for `In progress` the ticket is
in a sprint or its refusal was said, or the move was skipped as step 1
gives.
