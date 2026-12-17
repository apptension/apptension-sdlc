# apptension-review changelog

## 0.7.10

- The reversibility tier rule now covers CI spend. The cost of running the repo's existing CI on a pull request or its merge is not, on its own, a reason for `One-way door`. A change to CI that makes later pull requests or merges start spending money is `One-way door`. To get the new rule in an installed review prompt, re-run `code-review-setup`.

## 0.7.9

- The reversibility tier now judges what a change does once deployed. Planning, the pre-PR review, the installed review prompt and the `code-review` skill state one rule in the same words: a change is `One-way door` when, between the deploy and a revert, it changes or loses stored data, messages, money, external systems or public contracts that a revert does not put back without more than re-running a step. A narrowed alert and a changeset a separate release step publishes are no longer read as `One-way door`; a dropped table, a shortened retention purge and a stopped write are.
