---
name: check-edge-cases
description: Edge-case check, called by plan-issue, review-change and pr-checks. Lists each mechanism a change adds or alters and marks it on four fixed axes, inputs, environment, callers and paths, and lifecycle. Also use when asked to check a change's edge cases.
---

# Check edge cases

A reviewer who checks the cases they happen to think of leaves the rest of
each class to later rounds, one case per round. This skill names the cases
up front: every **mechanism** a change adds or alters, checked on four
fixed **axes**, with a **mark** on each.

The caller names what to check: a plan, a diff, or a finding's class. The
caller also says what a `found:` mark becomes in its own process.

## 1. List the mechanisms

A mechanism is one unit of behaviour the change adds or alters: a parser,
a check, a command, a guard, a rule in a skill, a config key and what reads
it. Read the change and list each one in a line, with its `path:line` or
the plan step that holds it.

A mechanism the change only moves or renames still counts: its callers and
paths changed.

Done when every mechanism the change adds or alters is on the list.

## 2. Mark each mechanism on every axis

Check each mechanism along all four axes. Each axis lists the cases to
try.

| Axis | Cases |
|---|---|
| **Inputs** | Absent, empty, `null`, wrong type (a boolean read as a number, such as `version: true` passing as `1`), blank, duplicate, malformed; for a mechanism that matches text, a match inside a longer word or number, tried at both ends of the text it looks for, including text that ends in punctuation (`3/3` in `13/30`, `3/3.` in `3/3.5`) |
| **Environment** | A file, a directory, a broken link, a symlink inside and outside the repository; a network or external service that times out, errors or answers in part; the clock, time zones and dates |
| **Callers and paths** | Every caller, every alias and rename, and implicit paths: defaults, fallbacks, hooks, generated copies |
| **Lifecycle** | Fails midway, a concurrent change, a restart or rerun, older data or older peers, a source that changes after the mechanism reads it, such as a pull request body edited after a check ran |

Give each axis one mark:

| Mark | When |
|---|---|
| `checked` | You tried the axis's cases against the mechanism and every one holds |
| `found: <finding>` | A case breaks the mechanism. Name the case and what breaks, with `path:line` when there is one |
| `not applicable, because <reason>` | No case on the axis can reach the mechanism, and the reason says why |

A mark with no cases behind it is a blank. A blank is an unfinished
check, whatever the reason.

Done when every mechanism has a mark on all four axes.

## 3. Hand back the grid

Hand the caller one block per mechanism:

```text
<mechanism> (<path:line or plan step>)
  Inputs: <mark>
  Environment: <mark>
  Callers and paths: <mark>
  Lifecycle: <mark>
```

Done when the caller has the grid, with no axis blank.
