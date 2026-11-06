# Ensure a label

Read when a caller needs a provenance label on a repo before it files with
it: `setup`'s `repo-setup`, `log-friction`'s `friction-log` and
`audit-agent-readiness`'s `agent-readiness`. A provenance label records which
run filed an issue, so creating one is outside `issue-authoring`'s rule
against creating an area taxonomy while filing.

The caller passes `<owner>/<repo>`, the label's name, its description and,
optionally, its color. Drop `--color` when the caller names none, and
GitHub picks one. Check first, because `gh issue create --label <missing>`
fails the whole create:

```bash
gh api "repos/<owner>/<repo>/labels/<name>" --jq .name
```

| The check | Do |
|---|---|
| Prints the name | The label is present |
| Returns 404 | Create it, below |
| Fails another way, such as a 403 or a 5xx | Run the check once more. The same failure: the outcome is `unknown`. Hand back the error |

```bash
gh label create <name> --repo <owner>/<repo> \
  --description "<description>" --color <color>
```

On a failed create, check again: another run may have created it. Present
on the recheck: the label is present. Still 404: the label is absent, and
the create's error goes back with it.

Hand back the outcome:

| Outcome | Means |
|---|---|
| `present` | The label exists. The caller passes `--label <name>` |
| `absent` | GitHub confirmed the label missing, and creating it failed. The caller files without it, omitting its `--label` flag so `gh issue create` does not fail, and says so on that issue's `Filed:` line |
| `unknown` | The check failed for another reason, so nobody knows whether the label exists. The caller decides, as its own instructions say, and names the error |

Later filings in the same run to the same repo reuse the outcome, with no
second attempt.

Done when the caller has `present`, `absent` or `unknown`.
