---
name: leave-github-comments
description: Use whenever leaving comments on GitHub.
---

# Leaving PR Comments

Prefix every agent-authored comment left on the user's behalf with this GitHub
note callout:

```md
> [!NOTE]
> 🤖 **<model> responding on behalf of <user>**

Actual comment starts here.
```

Use the verified public name of the model that wrote the comment, and the
user's name or GitHub login.

If the harness does not expose a model name, use the harness name. Do not guess.

Before posting, check the entire comment, including quoted text and
attachments, for secrets and private details.

Keep the attribution inside the note and the actual reply outside it. The
context line must start with the robot emoji. Do not add a horizontal rule,
Setext underline, heading, signature footer, or a second attribution.

Apply this format to top-level PR comments, inline review comments, replies to
bots or reviewers, and written explanations used before resolving or
dismissing feedback. Do not add it to PR descriptions, commit messages, or text
the user explicitly asked to post verbatim without attribution.

Write the comment itself in a direct style:

- Lead with the conclusion.
- Cite the relevant code, behavior, check, or reproduction.
- Keep it concise and avoid filler, canned thanks, or status narration.
- Distinguish verified facts from judgment.

Preview the final Markdown before posting so quoting and blank lines render as
shown. After posting, verify that GitHub returned the comment or review URL.
Resolve a review thread only after its response was posted successfully.

## In this plugin

These rules add to the ones above for the comments the SDLC skills post.

- **The note applies to every comment posted through the user's account**:
  issue comments as well as pull request comments. A CI job posting under
  its own bot or API-key identity is attributed by that identity and adds
  no note.
- **`<user>`** is the login `gh api user --jq .login` prints, unless the
  user gave a name to use.
- **A labelled comment keeps its label line.** A Plan handoff, an Agent
  context, a Scope refined or a Left out comment opens with the note, then a
  blank line, then its bold label line: `**Plan handoff**`,
  `**Agent context**`, `**Scope refined** · <date> · body <hash>` or
  `**Left out** · <date> · <reason>`. Readers find the label on
  the first line after a leading `> [!NOTE]` block, so the label line comes
  right after the note, with nothing between them but that blank line.
- **A bot command goes out as given.** A comment a bot parses as a
  command, such as a review trigger like `@codex review`, carries no note,
  because the note can keep the bot from matching it.
- **One note per comment.** An edit keeps the existing note and changes
  only the reply under it. Before you retry a post that failed or returned
  no URL, read the thread: when the first attempt landed, keep it rather
  than posting a second copy.

Adapted from [tstack leaving-pr-comments](https://github.com/t3dotgg/tstack/blob/main/skills/leaving-pr-comments/SKILL.md).
Copyright (c) 2026 Theo Browne. See [LICENSE](LICENSE) for the MIT license.
