# Open work on a finding

Read at step 10 under `dev-flow`, before the findings are shown, when step
6 collected any. **Open work** on a finding is an open issue or an open
pull request that already covers it. A red test on the integration branch
is the usual case: someone is often fixing it already.

## 1. Search

Take the keywords from each finding:

- its file path, without the line number;
- its error text, when it has a distinctive one, such as `ENOBUFS` or an
  exception name. A finding with no such text gets the path search only.

Drop quote characters from the keywords. Run one search per keyword, so an
issue that names only the path, or only the error, still matches:

| Search | Run when | How |
|---|---|---|
| Open issues | Always | The tracker skill. GitHub: `manage-github-issue`'s `Search open issues` on the checkout's repository, with the keywords and no label. Jira: `jira_search` with `project in (<every key the Issue tracker row records>) AND statusCategory != Done AND text ~ "<keywords>"`, passing `nextCursor` back as `cursor` until `isLast` is true |
| Open pull requests | The bindings' `Code host` row is GitHub | `manage-github-issue`'s `Search open pull requests` on the checkout's repository, with the keywords |

Leave out the ticket this run works. With a `Code host`
other than GitHub, say once that open pull requests went unchecked.

A result is **open work** on the finding when its title or body is about
the same problem. A common path such as `README.md` matches unrelated
work: read each result and keep only the ones about this finding.

A search that fails leaves the finding's open work **unknown**: keep its
error for the list.

Done when every finding has its open work, none, or unknown with an error.

## 2. Show it

Under each finding's line in step 10's list, add one line:

| Open work | Line |
|---|---|
| One or more matches | `Already tracked in #N (open issue)` or `(open pull request)`, every match, comma-separated. A Jira match is named by its key: `Already tracked in GA-240 (open ticket)` |
| None | No line |
| Unknown | `Open work unknown: <the error>` |

## 3. Act on a pick

| The picked finding | Do |
|---|---|
| Has open work | Offer a comment on the match in place of a new issue. With several matches, ask which one. Draft the comment: the finding's `path:line`, what breaks, and where this run met it. Put it before the human. Post it only on a yes of its own, through the skill of the match, whatever the tracker: a GitHub issue or pull request, `manage-github-issue`'s `Post a comment`, as a note on a duplicate issue; a Jira ticket, `manage-jira-ticket`'s `Post a comment`. A no files nothing for that finding, and it goes into Left undone with its `Already tracked in #N` |
| None, or unknown | Draft a new issue per step 10, as for any finding |

Done when every picked finding is commented on, filed, or declined.
