<Ticket reference: what the tracker skill's `Ticket reference for a pull request` returns, such as `Closes #<N>`, `Refs #<N>` or the Jira ticket URL.>

<!-- agent-context -->
<Keep this marker only when an Agent context comment follows. It tells the
review workflow to wait for that comment. Delete the line otherwise.>

## Summary

<What changed and why. Three sentences at most. Not a retelling of the issue.>

## System diff

**Map:** <Every feature and overlay domain the change touches, from `sdlc-tools system-diff`. With neither: the top-level directories with file counts, and why there is no Feature Map.>

**Parts:**
- <Name from the Map>: <what a user, operator or caller notices before, then after, in product words.>

<details><summary>Files</summary>

- <Name from the Map>: <its changed paths>
- Other: <the unmapped paths>
- Contracts (<default | overlay>): <matched paths, or none>
- Migrations (<default | overlay>): <matched paths, or none>

</details>

## Design decision

<Design track: the design in two sentences, plus where the spec lives. Direct track: "Direct track — <the reason it met all four criteria>". Micro track: "Micro track — <the named surface>, promotion <did not fire | fired, and the track it moved to>".>

## Product decisions

<One line per product decision the plan carries: "<question> → <answer>". "None" when the plan has none.>

## Experience

<UI: states shipped; imagery (or a no-art note); motion / a11y; verified at ~360×640 and in both themes. Otherwise: "N/A — no user-facing UI".>

## Verification

```
<command>   → <actual result, e.g. "42 tests passed">
<command>   → <actual result>
```

## Merge danger & rollback

- **Tier:** <`Composes` | `Extends` | `One-way door`>, <the reason in a clause>
- **Danger:** <What could break after merge with every check green. "None found" only after reading the Contracts and Migrations lines.>
- **Rollback:** <`Composes` and `Extends`: "Revert the merge commit.", plus anything a revert leaves in place. `One-way door`: the plan's rollback plan, as Undo, Cannot be undone, Signal and Who acts.>

## Left undone

<A list of what is deferred or out of scope, including every finding offered at step 10 and not filed or commented on, with its "Already tracked in" line when it has one, plus "Filed: #N" (GitHub) or "Filed: <ticket URL>" (Jira) for each one filed and "Commented on: #N" or "Commented on: <ticket URL>" for each one commented on. "Nothing" only when true.>

## <Overlay section heading>

<One section per `prSections` entry from the client overlay, filled per its guidance. Delete this placeholder when the repo has none.>

<!-- apptension-sdlc:version=<version> bindings=<hash> -->
