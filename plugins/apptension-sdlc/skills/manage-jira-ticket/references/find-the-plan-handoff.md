# Find the plan handoff

Find the ticket's newest Plan handoff and join its parts.

Work from the comments [Read the ticket](read-the-ticket.md) fetched.

1. Take the newest comment whose first line contains a bolded
   `**Plan handoff**`. Match it anywhere on the first line: the server
   prefixes a marker. The newest counts, whoever wrote it.
2. When it is split, collect every part headed
   `**Plan handoff** · part <i>/<n>`, from `1/<n>` to `<n>/<n>`, in order.
3. Hand back the handoff text, its comment URL, its creation time, and the
   ticket's `status`. For a split handoff, return part 1's URL and creation time.

No such comment: say so to the caller. Done when the handoff, or the absence
of one, is with the caller.
