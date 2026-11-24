# Find the plan handoff

Read when a caller needs the ticket's Plan handoff: `plan-issue` under
`dev-flow`, a standalone `implement-issue` at step 2, or `refine-scope`
settling the ticket's state.

```bash
uv run --project "$T" sdlc-tools ticket handoff <ref>
```

The command takes the newest comment whose label line carries
`**Plan handoff**`, whoever wrote it. The label line is the comment's first
line, or the first line after a leading `> [!NOTE]` attribution note and
the blank lines below it. A split handoff, `**Plan handoff** · part <i>/<n>`,
is joined from part 1 to part n. The command drops each part's
`<details><summary>` line, which carries one of the Plan handoff summary
texts from [Post a comment](post-a-comment.md#collapse-the-agent-detail),
and its last `</details>` line. Every other line stays.

| Output | Hand back |
|---|---|
| `found: false` | No handoff: say so to the caller |
| `missingParts` lists a part | The handoff is incomplete: name the missing parts, and treat it as none |
| Otherwise | `text`, the unwrapped handoff; `url` and `createdAt`, part 1's for a split one; and the issue's `state` |

Done when the handoff, or the absence of one, is with the caller.
