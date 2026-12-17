# The filing gate

Read at step 6 to find what is already filed, and at step 8 to file. Each
filed issue fixes one finding in the audited repo, and goes to that repo's
own tracker, per its `Issue tracker` binding: GitHub Issues, or Jira with
the row's recorded keys. A repo without the row is read from its remote:
GitHub Issues on a GitHub remote. Any other case: ask the human where to
file, before the question below.

## The marker

Every filed body carries a marker with the finding's id. Re-runs
deduplicate on the id.

| Tracker | Marker |
|---|---|
| GitHub | The body's first line, `<!-- agent-readiness:<id> -->`, which rendered markdown hides |
| Jira | The description's last line, `Audit id: agent-readiness:<id>`. Jira's converter drops raw HTML, so the marker stays visible |

## Find what is already filed

Run at step 6, before the report. The reads are safe before the gate.

| Tracker | Read |
|---|---|
| GitHub | `manage-github-issue`'s `Search open issues`, with keywords `"agent-readiness" in:body` and no label. GitHub search indexes HTML comments, so the search finds the marker on an issue filed without the label |
| Jira | `jira_search` with `jql: 'project in (<every recorded key>) AND statusCategory != Done AND text ~ "\"Audit id\""'` and `fields: ["description"]`, passing `nextCursor` back as `cursor` until `isLast` is true |

A finding whose `agent-readiness:<id>` appears in a returned body or
description is already filed. A read that fails means nothing is known to be
filed: say so once, with the error, and the file-time searches below still
run.

## Ask

> File any of these on <tracker>? (numbers, or none)

An answer of `none` files nothing and ends the gate.

## For each picked number

In order:

1. Search the tracker for an open issue on the same defect, by keywords
   from the finding's problem. GitHub: `manage-github-issue`'s `Search
   open issues` with the keywords. Jira: `jira_search`
   with `project in (<every recorded key>) AND statusCategory != Done AND
   text ~ "<keywords>"`, passing `nextCursor` back as `cursor` until
   `isLast` is true. A match: show it, and offer a comment on it in
   place of a new issue. The comment takes a yes of its own, and goes to
   the tracker by name: GitHub, `manage-github-issue`'s `Post a comment`,
   as a note on a duplicate issue; Jira, `manage-jira-ticket`'s `Post a
   comment`. A search that fails leaves duplicates unknown: say so with the
   error, and draft only on the human's word for that finding.
2. Draft the issue in full per `issue-authoring` and put it before the
   human. The body carries the marker. Context / Why carries the problem
   and its evidence. What needs to be done carries the fix, its layer, and
   why no higher layer works. Filing runs on that issue's yes, per
   `issue-authoring`.

Each body argues on the audited repo's own terms. A reader of the issue has
never heard of this audit, so the body names no skill and no process, only
the defect, its evidence and the fix.

## The `agent-readiness` label

GitHub only. The label marks the issues an audit filed for a human
browsing the tracker. Deduplication reads the marker, so an issue filed
without the label still counts as filed. Every issue this gate files
carries `agent-readiness` beside the area label `issue-authoring` picks.

Before the first filing in the run, invoke `manage-github-issue`'s `Ensure
a label` with name `agent-readiness`, description `Makes the repo safer
for agents to work in` and color `BFD4F2`. Pass `--label agent-readiness`
only when the outcome is `present`. On `unknown`, show the error and ask
whether to file without the label, and file only on a yes. On `absent`,
file without it and say so on that issue's `Filed:` line. Later filings in
the run reuse the outcome.

Done when every picked finding is filed, commented on or declined, and the
human has a `Filed:` line with the URL for each one filed.
