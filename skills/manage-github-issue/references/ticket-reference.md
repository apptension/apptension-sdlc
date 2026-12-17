# Ticket reference for a pull request

Give the ticket reference that the pull request body carries.

| Reference | Content |
|---|---|
| Closing keyword | `Closes #N`, whatever the `Issue tracker` binding. It moves the board card to Done on merge, and the merge closes the issue. A ticket planned as several pull requests carries it on the last one only, as the next section says |
| Jira ticket link | None. A GitHub issue under a Jira tracker gets no Jira link |
| A ticket filed during the run | `Filed: #N` |

## A ticket planned as several pull requests

The ticket's body plans several pull requests when it splits the work
into more than one, such as "Ship it in four pull requests" over a
numbered list. Place this pull request in the body's order:

| This pull request | Reference |
|---|---|
| The last one the body plans | `Closes #N` |
| Any earlier one | `Refs #N`. It links the issue and leaves it open for the pull requests still to come |

A body that plans one pull request, or names no split, gets `Closes #N`.
