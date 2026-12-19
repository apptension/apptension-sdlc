# Filing SDLC findings

Read when the report holds SDLC findings, before asking the SDLC question.

## The destination

The optional `SDLC feedback` row of the bindings
`uv run --project "$T" sdlc-tools bindings` prints names it.
Exit 2 means a bindings row holds a value outside its list: **stop** and
show its `error:` and `hint:` lines, so the human fixes the row.
SDLC findings go to GitHub, whatever the `Issue tracker` binding reads: the
duplicate search, the labels and the filing all follow `issue-authoring`'s
GitHub path against the destination.

| `SDLC feedback` row | Destination |
|---|---|
| `<owner>/<repo>` | That GitHub repository |
| `none` | No filing. Each picked finding is drafted per `issue-authoring` and printed, with no duplicate search and no yes to wait for |
| Absent | `apptension/apptension-sdlc` |

**External** means the destination is a repository other than this one.

## The question

| Destination | Ask |
|---|---|
| External | SDLC findings file to `<owner>/<repo>`, a repository outside this project. Some accounts cannot create issues there. File any of them? (numbers, or none) |
| This repository | File any of the SDLC findings on `<owner>/<repo>`? (numbers, or none) |
| `none` | The bindings set `SDLC feedback` to `none`, so SDLC findings are not filed. Print any of them as drafts to pass on? (numbers, or none) |

## The draft

Everything that reaches an external destination is repo-neutral: the issue,
a comment on a duplicate, and the search keywords. The issue carries its
whole case in its body, with no Agent context comment.

An external or printed draft states the SDLC gap and its
fix as a general case, such as "a repo whose test command needs an
environment variable", and carries no client or project name, repository
path or URL, code, ticket key or person. The SDLC's own skill and step
names stay. Say so with the draft:

> This draft goes outside the project, so it names no project detail. Check
> it before it leaves.

A draft for this repository keeps its paths and evidence.

Every draft, external, printed or for this repository, ends with the
provenance line from step 1 of the parent skill. Its version and hash name
no project detail, so an external draft keeps it.

Every printed draft lists its labels on a `Labels:` line that includes
`friction-log` beside any area label `issue-authoring` picked. The parent
skill's `friction-log` section governs when the destination also gets that
label on a filed issue.

## A refused filing

`gh issue create` can fail on permissions or on an organization or
enterprise policy. Leave the failure as it stands, under the account the
session uses. Print the approved draft in full (title, labels including
`friction-log`, body) in a fenced block, and say once:

> Filing to `<owner>/<repo>` was refused: <the `gh` error>. The draft is
> above, to file or pass on. Setting `SDLC feedback` to `none` in the
> bindings makes later runs print SDLC drafts without a filing attempt.

Print every later SDLC draft in this run the same way, without a filing
attempt.

Done when every picked SDLC finding is filed, commented on or printed.
