# Checks by layer

Read at step 3 for the codebase, static analysis and human review tables,
and at step 5 for the environment table and `Suite duration`. Each check names
what to read and when the result is a finding. Read the code the step 2
mistake classes point at before the rest of the tree.

## Codebase

| Check | Read | A finding when |
|---|---|---|
| One way per task | Modules, helpers and wrappers that do the same job: HTTP clients, date handling, data access, logging, configuration loading | Two or more ways exist, and nothing marks one as the supported way |
| One source of truth | Lists kept in step by hand: an enum and its switch, a route table and its docs, a schema and a copy of its fields, a version in several files | A change to one copy needs a matching edit to another, with nothing generating or checking it |
| Nothing to copy that should not be copied | Dead code, deprecated modules, old patterns still in the tree | An agent copying the nearest example would copy one of them. A mistake class from step 2 naming the copy is the strongest evidence |
| Strict types | The type checker's configuration: `strict` and its parts in `tsconfig.json`, `mypy` or `pyright` strictness, `any` and `# type: ignore` counts | The settings let a wrong value through that a stricter setting would reject |
| Readable units | File and function length | A file or function so long that an agent editing one part cannot hold the rest. Report the largest few, with line counts |

## Static analysis and tests

| Check | Read | A finding when |
|---|---|---|
| Same command locally and in CI | The lint, type and test commands in the manifests, against the commands the CI workflows run | CI runs a command, a flag or a configuration a local run does not, so a change green locally goes red in CI, or the reverse |
| Limits on new violations | Lint rules and size or complexity limits, and how the repo handles existing violations | A rule the repo needs stays off because existing code breaks it. A baseline of existing violations, a count that may only fall, or a per-line exception would let it block new violations without a full cleanup first |
| Errors that name the fix | The messages of the repo's custom lint rules and CI checks | The message says what is wrong and not what to use instead |
| Tests that can fail | Tests with no assertion, assertions on mocks only, snapshots nobody reads, tests skipped without a reason | A test would still pass with the behaviour it names broken |
| No fixed waits | `sleep`, fixed timeouts and retry loops in tests and test helpers | A test waits a fixed time for a condition it could wait on, or retries until it passes |
| Suite duration | Probe 2's timing, settled at step 5, or CI's recent run durations | The suite takes long enough that an agent skips it or runs it in the foreground past its limit. Name the duration and the slowest files |

## Environment

Most of these come from the probes in [probes.md](probes.md). Read the
configuration first, so each probe knows what to expect.

| Check | Read | A finding when |
|---|---|---|
| One command to green | The documented bootstrap: `README`, contributing docs, `Makefile`, manifest scripts | A fresh worktree needs more than one documented command, or any undocumented step, to pass verification |
| Pinned toolchain | `.nvmrc`, `.node-version`, `.tool-versions`, `packageManager`, `.python-version`, `rust-toolchain.toml`, `go.mod`'s `toolchain` | A tool the build needs has no pinned version, or the pin and CI disagree |
| Parallel isolation | Ports, database names, cache and temp directories, files under `HOME`, shared accounts and rate-limited services the dev server or the tests use | Two worktrees on one machine would share one of them |
| Side effects on shared state | Scripts and their hooks (`pre*` and `post*` scripts, build steps) | A routine command writes to a shared database, a remote service or a cloud account. A build that runs migrations is the common case |
| Secrets out of transcripts | How commands read credentials, and what they print | A command prints a secret, or the documented setup has the agent paste one into a command line |

## Human review

| Check | Read | A finding when |
|---|---|---|
| What needs a human | The review rules: `CODEOWNERS`, branch protection, required reviews | A mistake class from step 2 still reaches human review because no earlier layer catches it. The finding names the earlier layer that could |
| Draft and ready automation | How pull requests move from draft to ready, and what runs on each | A human does by hand a move a rule could make, or a check runs only after the move |

The absence of automated review is a `setup` checklist entry, so it goes
under **Covered by setup**.

Done when every check above has a finding, a pass or a `not run` reason.
