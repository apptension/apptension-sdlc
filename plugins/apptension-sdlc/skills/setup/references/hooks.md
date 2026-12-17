# Guardrail hooks

Read at step 5, for the gate's hooks question, and at approval item 8,
which writes what a yes releases.

`apptension-sdlc` ships two hooks that stay off until the repo turns them
on under `hooks:` in `.ai/sdlc/overlay.yaml`:

- `guard` denies a force-push, `git reset --hard`, an edit to a secrets
  file and a hand-edit to a path the overlay lists under `generated`. It
  tells the agent when an edit touches a `protected` path.
- `context` gives the agent the brief, why note or conventions file that
  matches a path it reads or edits.

## The question

Read the current keys with the tool, `T` as in step 2:

```text
uv run --project "$T" sdlc-tools overlay match
```

| Output | Do |
|---|---|
| `hooks.guard` and `hooks.context` both `true` | Ask nothing. Print `Guardrail hooks: on, from .ai/sdlc/overlay.yaml` under the bindings table |
| `errors` holds entries | Ask nothing. The `Could not determine` line names the overlay and says `sdlc-tools inspect` lists its problems |
| Anything else | Ask the question below, beside the E2E question |

```
Guardrail hooks: apptension-sdlc ships two hooks, off until a repo turns
them on. The guard stops an agent from force-pushing, running
`git reset --hard`, editing a secrets file such as .env, or hand-editing a
file the overlay lists as generated, and tells it when an edit touches a
protected path. The context hook hands the agent the brief or conventions
file for each path it reads or edits. A yes turns both on in
.ai/sdlc/overlay.yaml and adds matching deny rules to
.claude/settings.json, which Claude Code enforces even without the plugin.
(yes / no, default yes)
```

A yes names the hooks effect in the approve prompt: "And the guardrail
hooks are turned on: `hooks:` in .ai/sdlc/overlay.yaml, and deny rules in
.claude/settings.json." A no leaves it out, and the question returns on
the next run.

## Approval item 8

Write both files uncommitted, and add each path written to the run's file
list.

1. **The overlay.** No `.ai/sdlc/overlay.yaml`: write one holding
   `version: 1` and the block below. An overlay without a `hooks:` key: add
   the block at its end. An overlay with one: set both keys to `true` in
   place, and leave every other line as it is.

   ```yaml
   hooks:
     guard: true
     context: true
   ```

2. **`.claude/settings.json`.** Add each rule below to `permissions.deny`
   that the list lacks, and leave every other key and rule as it is. No
   file: write one holding only these rules. A file that does not parse:
   write nothing, and the summary's `Written` group says so.

   ```json
   [
     "Bash(git push --force:*)",
     "Bash(git push -f:*)",
     "Bash(git push --force-with-lease:*)",
     "Bash(git reset --hard:*)",
     "Edit(**/.env)",
     "Edit(**/.env.local)",
     "Edit(**/*.pem)",
     "Edit(**/*.key)",
     "Edit(**/*.p12)",
     "Edit(**/*.pfx)",
     "Edit(**/id_rsa)",
     "Edit(**/id_ed25519)"
   ]
   ```

   These rules cover less than the guard hook. A Claude Code rule matches a
   command by its prefix, so the hook catches forms the rules miss, such as
   `git push origin main -f`. The file rules name exact files, so
   `.env.production` or `id_rsa_work` pass them, and only the hook denies
   those: a `.env.*` rule would also deny the `.example` copies.

Setup writes no `generated` entries, because it cannot tell which files a repo
generates. The summary's `Written` line for the overlay adds "List
generated files under `generated:` in .ai/sdlc/overlay.yaml so the guard
blocks hand-edits to them."

Done when both writes have run, or each one that could not is named for
the summary.
