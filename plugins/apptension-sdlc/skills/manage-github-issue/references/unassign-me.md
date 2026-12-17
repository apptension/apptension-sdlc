# Unassign me

Remove the account running this session from the ticket's assignees.

```bash
gh issue edit <N> --remove-assignee @me
```

A bot- or CI-driven run with no personal account has nothing to remove.
Note it and continue. Done when the assignee is removed or the failure is
noted.
