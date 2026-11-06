# Unassign me

Read when `refine-scope` sends a product question back under `dev-flow`,
after step 4 assigned the dev to the ticket.

    jira_update_issue(issueKey: "GA-240", assignee: null)

Passing `null` clears the assignee. Every other field stays as it is.

Compare the host of the issue URL in the response with the recorded site:

| Response | Do |
|---|---|
| Host matches | Continue |
| Host differs | **Hard stop.** The edit landed on another company's ticket. The human points the entry at the recorded site, then restores that ticket's assignee by hand |
| No URL, or a failed call | Report what the call returned and continue. The caller ends its run either way |

Done when the assignee is cleared or the failure is reported.
