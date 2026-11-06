# Refine the scope

Read when the scope owner refines a ticket before anyone builds it. The
person running the session is the scope owner, or speaks for them.

## 1. Read the ticket

Resolve the tracker by `run-preflight`'s step 2 rules, `Resolve the
tracker`, Jira site and key checks included: this operation writes to the
ticket, and a wrong site is another company's Jira. A stop there ends the
run. Then read the ticket through the tracker skill's `Read the ticket`,
and settle the ticket's **state**, the first row
that holds:

| State | How to tell |
|---|---|
| Closed | The read says closed, or the Jira status is a done status |
| Started | An open pull request closes the ticket, or its status reads In progress or later |
| Planned | The tracker skill's `Find the plan handoff` returns one |
| Open | Anything else |

Jira's read carries the status. Under GitHub, read the board status and the
pull requests in one call:

```bash
gh api graphql -F o=<owner> -F r=<repo> -F n=<N> -f query='
  query($o: String!, $r: String!, $n: Int!) { repository(owner: $o, name: $r) {
    issue(number: $n) {
      projectItems(first: 100) { pageInfo { hasNextPage endCursor }
        nodes { project { number owner {
            ... on Organization { login } ... on User { login } } }
          fieldValueByName(name: "Status") {
            ... on ProjectV2ItemFieldSingleSelectValue { name } } } }
      closedByPullRequestsReferences(first: 100) { pageInfo { hasNextPage endCursor }
        nodes { number state } } } } }'
```

- An issue can sit on several projects. Read the status only from the item
  whose project owner and number match the bindings' `Board` row, and
  ignore every other project.
- Where `hasNextPage` is true, fetch the next page with
  `after: "<endCursor>"` on that connection before deciding.
- Only a pull request whose `state` is `OPEN` counts.

No `Board` row, no item on that board, or a status the call cannot read:
the board says nothing, and the table still decides. A closed ticket stays
Closed. Started then rests on an open pull request, or on the scope owner
saying someone has started it.

Done when the body, every comment and the state are in hand.

## 2. Find the gaps

Run every check in [the-bar.md](the-bar.md), the three that need the scope
owner included. Each gap becomes one product question.

For `Not already built`, when the session runs in the product's own
repository, search it for the behaviour the ticket asks for, and put what
you find in front of the scope owner with the question.

Done when every check has passed or produced its gaps.

## 3. Ask the product questions

Ask the scope owner one product question at a time, and wait for each
answer. Name the gap, quote the words that fail, and offer the readings the
ticket suggests:

> Terms defined: "venue" and "partner" both appear, and the partner page is
> the venue's page. Can a user follow a venue that is not a partner, or are
> they one thing?

Keep every question on WHAT the ticket delivers: rules, limits, terms, and
what the user sees. Stack, files, data model and approach stay with the dev.
An answer that names a technical choice runs the `Technical choices cited`
check: ask which client or contract requirement makes the choice. With one,
the criterion cites it. Without one, the choice leaves the criteria, and the
dev makes it.

A question only someone outside the session can answer, such as the client
or legal, does not block the others. Draft it as a comment that names who
must answer, and continue.

Done when every gap has a decision or a drafted question for someone else.

## 4. Draft the new body

Write each decision into the part of the body it governs: a rule into the
criterion that needs it, a term's meaning where the term first appears, an
edge case as its own criterion. Remove an open-questions section once every
question in it has a decision. Keep the ticket's own sections and wording
wherever no decision touches them.

Show the scope owner the whole draft, and the drafted questions for others,
and wait for their approval. A change they ask for goes into the draft, and
the whole draft goes back to them.

Done when the scope owner has approved the draft.

## 5. Write by state

Read the ticket again through `Read the ticket` first. The interview can
take a while, and someone may have edited the body, commented or changed
the status since step 1. When anything changed, settle the state again,
show the scope owner what changed, fold it into the draft, and get their
approval of the new draft before writing. Never write over an edit the
scope owner has not seen.

| State | Write |
|---|---|
| Open | Write the body through the tracker skill's `Edit the body` |
| Planned | The same as Open. Then tell the scope owner the ticket's Plan handoff was written against the old body, name it by its date, and explain the [freshness rule](marker.md#plan-handoff-freshness) |
| Started | Keep the body. Post the change as a comment through the tracker skill's `Post a comment`, opening with a mention of the assignee: what changes in which criterion, and why. Then offer a follow-up ticket for the change through `issue-authoring`, which drafts it and files it on the scope owner's yes |
| Closed | Keep the body. File a follow-up ticket for the difference through `issue-authoring`, on the scope owner's yes. The rest of this step and step 6 apply to the follow-up ticket |

Post each drafted question for someone else through `Post a comment`. The
comment stays fully visible, with no `<details>` block. A ticket with a
question still out ends here, Not ready, with no marker: the scope owner
runs `Refine the scope` again once the answer lands.

Done when the body, the comment or the follow-up ticket is written, and
every drafted question is posted.

## 6. Post the marker

Runs when the written body passes every check and no question is out:
the Open and Planned states, and the follow-up ticket of the Closed
state. A Started ticket gets no marker, because its body stays as it was.

1. Read the ticket again through `Read the ticket`.
2. Hash that body, per [marker.md](marker.md#the-body-hash).
3. Post the marker through `Post a comment`, in the format in
   [marker.md](marker.md#format).

Done when the marker is posted, or the step does not run for this state.
