# Search open pull requests

Search a repository's open pull requests by keywords.

The caller passes `<owner>/<repo>` and keywords:

```bash
gh pr list --repo <owner>/<repo> --state open --limit 1000 \
  --search "<keywords>" \
  --json number,title,url,body
```

Keep `--limit` on every call: `gh pr list` returns 30 pull requests
without it. Draft pull requests are open and come back with the rest.

Hand back the list. A command that exits non-zero: hand back its error,
and the caller decides what an unknown result means for it.

Done when the caller has the list, or the error.
