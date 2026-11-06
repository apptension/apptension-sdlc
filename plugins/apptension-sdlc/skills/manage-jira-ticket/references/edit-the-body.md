# Edit the body

Read when `refine-scope` writes the body the scope owner approved.

    jira_update_issue(issueKey: "<key>", description: "<markdown>")

The server converts the markdown and replaces the description. Every other
field stays as it is. Jira keeps the earlier description in the ticket's
history.

Compare the host of the issue URL in the response with the recorded site:

| Response | Do |
|---|---|
| Host matches | Continue, and hand the URL back |
| Host differs | **Hard stop.** The edit landed on another company's ticket. The human points the entry at the recorded site, then restores that ticket's description from its history |
| No URL, or a failed call | **Stop** and report what the call returned |

A response that says the conversion degraded part of the markdown: name
what it degraded to the caller, which shows the scope owner.

Done when the edit passed the site check.
