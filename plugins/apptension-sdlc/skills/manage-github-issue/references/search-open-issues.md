# Search open issues

Read when a caller looks for open issues before it files: `setup` and
`audit-agent-readiness` finding issues their marker already names, and
`log-friction` and `audit-agent-readiness` searching for a duplicate.

The caller passes `<owner>/<repo>` and a label, keywords, or both:

```bash
gh issue list --repo <owner>/<repo> --state open --limit 1000 \
  --label <label> --search "<keywords>" \
  --json number,title,url,body
```

Drop `--label` or `--search` when the caller passed none. Keep `--limit`
on every call: `gh issue list` returns 30 issues without it, and a marker
on the 31st reads as not filed.

A label the repo lacks returns an empty list and exit 0, the same as a label
no open issue carries. Hand back the list. A command that exits non-zero:
hand back its error, and the caller decides what an unknown result means
for it.

Done when the caller has the list, or the error.
