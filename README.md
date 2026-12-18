# Apptension SDLC Toolkit

Apptension's public plugin marketplace — SDLC processes, code and infrastructure review, E2E test generation, and frontend craft, as installable plugins for Claude Code, Cursor, Codex, OpenCode, pi, Kiro, and Antigravity.

> **This repository is generated.** It is built from Apptension's internal
> toolkit repo and force-synced on every release, so any commit made here is
> overwritten. Open issues and pull requests upstream, not here.

## Plugins

- **apptension-e2e-testing** — Apptension E2E testing — generates Playwright end-to-end test specs from a ticket's description, its diff, and its unit tests — plus a testing-guide section when the ticket carries one — then verifies they run.
- **apptension-frontend-craft** — Award-informed product experience skills for AI coding agents: complete UI states, interaction craft, supporting imagery, forms, polish passes, and anti-slop visual design. Complements Superpowers and Apptension SDLC so frontend work ships calm, original, and complete — not template-blank.
- **apptension-review** — Apptension review skills — methodical assessments of code, infrastructure, and security, plus a full project audit with scored, comparable reports. Findings and reports only; no code changes.
- **apptension-sdlc** — Apptension SDLC processes as skills plus bundled docs: paired human guidance and portable agent contracts for how we work.
- **superpowers** — Complete software-development methodology for AI coding agents: TDD, systematic debugging, brainstorming, plan-driven execution, and ~50 composable skills.

## Install

### Claude Code

```
/plugin marketplace add https://github.com/apptension/apptension-sdlc
/plugin install <plugin>@apptension-sdlc
```

Or from a shell:

```
claude plugin marketplace add https://github.com/apptension/apptension-sdlc
```

### Cursor

Open the plugin browser, add `https://github.com/apptension/apptension-sdlc` as a marketplace, then install
the plugins you want.

### Codex

Add `https://github.com/apptension/apptension-sdlc` as a marketplace; the manifest is
`.agents/plugins/marketplace.json`.

### OpenCode

Add the package to `opencode.json`:

```json
{
  "plugin": ["apptension-sdlc-toolkit@git+https://github.com/apptension/apptension-sdlc.git"]
}
```

Then choose plugins in `.opencode/apptension.json`:

```json
{ "plugins": ["apptension-e2e-testing", "apptension-frontend-craft", "apptension-review", "apptension-sdlc"] }
```

Do not list `superpowers` in `apptension.json`: it installs as its own
OpenCode package. Add it to the same `plugin` array instead:

```json
{
  "plugin": [
    "apptension-sdlc-toolkit@git+https://github.com/apptension/apptension-sdlc.git",
    "superpowers@git+https://github.com/obra/superpowers.git"
  ]
}
```

### pi

```
pi install git:github.com/apptension/apptension-sdlc
```

Then choose plugins in `.pi/apptension.json`, same shape as above.

Do not list `superpowers` in `apptension.json`: it installs as its own pi
package:

```
pi install git:github.com/obra/superpowers
```

### Kiro

Add Custom Power → Import power from GitHub with `https://github.com/apptension/apptension-sdlc` installs **apptension-sdlc**.

For the other plugins, clone the repo, then Add Custom Power → Import power from a folder and pick the plugin's directory:

- `plugins/apptension-frontend-craft`
- `plugins/apptension-review`

Kiro loads skills, not slash commands, so invoke a skill such as `dev-flow` by name.

### Antigravity

Clone `https://github.com/apptension/apptension-sdlc`, then install a plugin with the Antigravity CLI:

```bash
agy plugin install /path/to/clone/plugins/apptension-e2e-testing
```

Or register the clone's `plugins/` directory in `~/.gemini/config/plugins.json` (global) or `.agents/plugins.json` (per-project):

```json
{
  "entries": [
    {
      "path": "/path/to/clone/plugins",
      "include_only": [
        "apptension-e2e-testing",
        "apptension-frontend-craft",
        "apptension-review",
        "apptension-sdlc"
      ]
    }
  ]
}
```

External plugins install from their own repositories:

- **superpowers**: clone `https://github.com/obra/superpowers.git` and run `agy plugin install /path/to/superpowers`

Antigravity loads skills and MCP servers from each plugin directory, not plugin command files, so invoke a skill such as `dev-flow` by name.
