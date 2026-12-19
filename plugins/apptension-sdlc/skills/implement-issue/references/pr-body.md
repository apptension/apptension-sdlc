# PR body

Read at step 10, before `gh pr create`, on every run.

## Structure

Take the body's structure from the repo's own pull request template, first
hit wins, else [pr-body-template.md](pr-body-template.md):

- `.github/pull_request_template.md`
- `PULL_REQUEST_TEMPLATE.md` at the repo root
- `docs/pull_request_template.md`
- a `PULL_REQUEST_TEMPLATE/` directory in `.github/`, the root or `docs/`:
  the template whose subject matches the work, or its only file

Matching is case-insensitive (`.github/PULL_REQUEST_TEMPLATE.md` is the
first).

Under a repo template, map step 10's fields onto its sections:

| Field | Section |
|---|---|
| Summary | Its what-and-why section |
| System diff | Its own section, right after the what-and-why section |
| Verification | Its testing or QA section |
| Merge danger & rollback | Its own `## Merge danger & rollback` section after the testing section, whatever risk or rollback heading the template has. The automated review and `code-review` find the tier by that heading. Point the template's own section at it in one line |
| Ticket reference | Where it puts issue references, else at the top |
| Provenance | None: the body's last line, after every section |
| A field with no home | Its own section, appended under the field table's heading |

## System diff

The section shows what the change touches, broad to narrow, so a reviewer
stops at the depth they need. `T` is `tools/sdlc-tools` beside the skill's
`SKILL.md`. Run it from the repository, on the pushed branch:

```bash
uv run --project "$T" sdlc-tools system-diff --diff origin/<integration branch>
```

Write three parts from its output:

| Part | Write |
|---|---|
| **Map** | One line naming every entry of `features` and `domains`. With neither, name the `areas` with their file counts, and give `featureMap.reason` in a clause |
| **Parts** | One line per name on the Map: what a user, an operator or a caller notices before and after the change, in product words. Paths and code names stay out of this part. The command cannot write it: read the diff |
| **Files** | A collapsed `<details>` block. Every path in `paths`, grouped under the Map's names, with the `unmapped` paths under `Other`. Then a `Contracts` line and a `Migrations` line, each listing its `matched` paths, or `none`, and marked `default` or `overlay` from its `source` |

In Files, a lockfile, and a directory the repo's instructions file
(`CLAUDE.md` or `AGENTS.md`) names as generated, is one line with its file
count. Each entry of `errors` is one line there too, as `path: message`,
and the section still ships.

Use one name per part: the name on the Map heads its line in Parts and its
group in Files.

## Merge danger & rollback

Three lines, or the rollback plan in place of the third:

| Line | Write |
|---|---|
| **Tier** | The plan's reversibility tier, `Composes`, `Extends` or `One-way door`, and the reason in a clause |
| **Danger** | What could break after merge with every check green: a caller, stored data, or an operator's routine that this change can hurt. `None found` only after reading the `Contracts` and `Migrations` lines above. A path on either line under a tier below `One-way door` gets a sentence here saying why a revert still undoes it |
| **Rollback** | `Composes` and `Extends`: `Revert the merge commit.`, plus anything a revert leaves in place, such as a cache or a config value. `One-way door`: the plan's rollback plan, its four parts as written: Undo, Cannot be undone, Signal, Who acts |

## Provenance

The body ends with the provenance marker, on its own line, after every
section. `T` is `tools/sdlc-tools` beside the skill's `SKILL.md`; when that
directory is absent, **stop** and say `apptension-sdlc` has to be
reinstalled, because the install is broken. Run it from the repository:

```bash
uv run --project "$T" sdlc-tools provenance .
```

Paste the line it prints as it is. It reads
`<!-- apptension-sdlc:version=<version> bindings=<hash> -->`: the plugin's
installed version, or `unknown` when the skill runs without its plugin, and
a hash of the Dev flow bindings rows, or `none`. An `unknown` version still
opens the pull request. The marker is an HTML comment, so a reader of the
rendered body does not see it. Under a repo template it goes last, outside
every section.

## Agent context goes in a comment

Detail for an automated reviewer (dropped Blocking findings, rejected
alternatives and why, gate criteria checked, a file the diff buries) goes
in a PR comment:

- Required when the pre-PR review recorded a dropped Blocking finding, per
  [pre-pr-review.md](pre-pr-review.md#3-act-on-the-findings). List each
  one: its `path:line`, the defect it claimed and why it was dropped.
- Optional otherwise; only for real detail beyond the body.
- No length limit, no ASD-STE rule. Invoke `leave-github-comments` before
  posting it and follow it: the attribution note, then a blank line, then a
  bolded `**Agent context**` line.
- Decide before `gh pr create`. A body this comment will follow carries
  `<!-- agent-context -->` on its own line, which holds the review up to 5
  minutes for the comment.
- Post it from the PR author's account, right after the PR opens: the CI
  review reads only the author's comments.

```bash
gh pr comment <N> --body "$(cat <<'EOF'
> [!NOTE]
> 🤖 **<model> responding on behalf of <user>**

**Agent context** — execution detail, not part of the description.

<rejected alternatives, gate criteria checked, buried file paths>

Blocking findings the pre-PR review dropped:
- `<path:line>`: <the defect it claimed>. Dropped because <reason>.
EOF
)"
```

Leave the dropped-findings list out when there is none.

Write facts a reviewer would otherwise rediscover; reviewers check stated
reasons against the diff.
