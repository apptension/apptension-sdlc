# Unassign me

Read when `refine-scope` sends a product question back under `dev-flow`,
after step 4 assigned the dev to the ticket.

```bash
gh issue edit <N> --remove-assignee @me
```

A bot- or CI-driven run with no personal account has nothing to remove.
Note it and continue. Done when the assignee is removed or the failure is
noted.
