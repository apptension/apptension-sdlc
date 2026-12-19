# Probe a disposable worktree

Read at step 5. The probes do what an agent starting work here does: take a
clean checkout to green, then work beside another agent. Each probe runs in
a **disposable worktree**, a linked worktree under a new temporary
directory outside the repo, removed at the end. The operator's own checkout
and its uncommitted changes stay untouched.

## Shared state needs a yes

**Shared state** is state the operator's checkout, another session or
another service relies on. The probes may write it only after a yes:

- a database or queue the probe did not start;
- a remote service, a cloud account or a staging site;
- any branch, and the git configuration and hooks every worktree of the
  repo shares, which a `prepare` script that installs hooks writes to;
- the repo's remote-tracking refs, objects and worktree records, which
  every worktree of the repo sees. The audit's own `git fetch`, `git
  worktree add` and `git worktree remove` write them under the one git yes
  `SKILL.md` step 1 asks. Any other command that writes them asks below;
- files under the operator's `HOME`, except the package-manager and build
  caches the bootstrap fills, such as `~/.npm` or `~/.cache`, which hold
  copies keyed by version.

Run the probes only on that git yes. On a no, mark probes 1 to 3 `not
run`, declined, and skip to the next step.

Before each command, read what it runs: the script body, the `Makefile`
target, the manifest script with its `pre` and `post` hooks, the
environment it reads. Then:

| The command | Do |
|---|---|
| Writes only inside the worktree or the temporary directory | Run it |
| May write shared state: runs migrations, seeds data, deploys, calls a remote write API, reads a non-local database URL | Ask, naming the command and what it may touch |
| You cannot tell | Ask, as for shared state |

> `npm run build` runs `prisma migrate deploy` against `DATABASE_URL`,
> which points at `db.example.internal`, not this machine. Run it for the
> probe? (yes / no, default no)

A no marks the probe `not run`, with the command and the reason. The command
is still evidence: a routine command with side effects on shared state is an
environment finding, whatever the answer.

Files git ignores, such as `.env`, are absent from a fresh worktree. When
the bootstrap needs one, ask before copying it from the operator's
checkout, and copy it into the disposable worktree only. A bootstrap that
needs a file git ignores is an environment finding either way. Print no
secret value: when a command echoes one, the report names the command.

## Probe 1: bootstrap a clean checkout

Check out the default branch as the remote holds it, never the operator's
current branch:

```bash
git fetch <remote>
probe_root="$(mktemp -d)"
git worktree add --detach "$probe_root/a" <remote>/<default branch>
```

Run the bootstrap the repo documents, as written, in `$probe_root/a`: the
`README`, the contributing docs, and any setup the repo's instructions
file (`CLAUDE.md` or `AGENTS.md`) describes.
Time it. Record
each command, its exit code and its duration. Every step you had to add,
guess or repeat beyond the documented sequence is a finding, cited with the
failure that forced it.

Done when the worktree is bootstrapped, or the step that stopped it is
recorded.

## Probe 2: run the verification commands

Run the `Verification` commands, or the test and lint commands step 1
found, in `$probe_root/a`. Run a command that may outlast the harness's
foreground limit in the background, and wait for it to exit. Record each
command's exit code, duration and failing tests.

A failure on a clean checkout of the default branch is a finding: the
repo is red before any agent touches it, or green only on someone's
machine.

Done when every command has exited and its result is recorded.

## Probe 3: two checkouts at once

```bash
git worktree add --detach "$probe_root/b" <remote>/<default branch>
```

Bootstrap `$probe_root/b` the way probe 1 did. Then start the verification
commands in both worktrees at the same moment, in the background, and wait
for both. Where the repo has a dev server, start it in both too, and stop
both once each has answered or failed.

Compare each worktree's result with probe 2's. Look for:

- a port already in use;
- one database, schema, cache or temporary directory written by both;
- a lock file, or a file under `HOME`, held by the other worktree;
- a rate limit or quota error from a shared service;
- a failure set that differs from probe 2's on the same commit, which
  marks a flaky or order-dependent test.

Each collision is an environment finding, cited by the command and the
error.

Done when both runs have exited, their results are compared, and both dev
servers are stopped.

## Clean up

Stop every process the probes started. Then remove the worktrees and the
directory:

```bash
git worktree remove --force "$probe_root/a"
git worktree remove --force "$probe_root/b"
rm -rf "$probe_root"
```

A step that fails is named in the report with the path left behind.

Done when no probe process runs and `git worktree list` shows neither
disposable worktree.
