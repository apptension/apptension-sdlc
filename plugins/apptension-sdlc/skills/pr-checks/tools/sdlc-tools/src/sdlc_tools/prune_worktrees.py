"""`sdlc-tools prune-worktrees`: remove worktrees whose pull requests merged."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .errors import UsageError


@dataclass(frozen=True)
class Worktree:
    path: Path
    branch: str | None
    locked: bool = False
    prunable: bool = False


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
    )


def _list_worktrees(cwd: Path) -> list[Worktree]:
    stdout = _git(cwd, "worktree", "list", "--porcelain").stdout
    worktrees: list[Worktree] = []
    path: Path | None = None
    branch: str | None = None
    locked = False
    prunable = False
    for line in stdout.splitlines():
        if line.startswith("worktree "):
            if path is not None:
                worktrees.append(
                    Worktree(path=path, branch=branch, locked=locked, prunable=prunable)
                )
            path = Path(line[len("worktree ") :])
            branch = None
            locked = False
            prunable = False
        elif line.startswith("branch "):
            ref = line[len("branch ") :]
            branch = ref.removeprefix("refs/heads/")
        elif line.startswith("locked"):
            locked = True
        elif line.startswith("prunable"):
            prunable = True
        elif line == "":
            if path is not None:
                worktrees.append(
                    Worktree(path=path, branch=branch, locked=locked, prunable=prunable)
                )
                path = None
                branch = None
                locked = False
                prunable = False
    if path is not None:
        worktrees.append(Worktree(path=path, branch=branch, locked=locked, prunable=prunable))
    return worktrees


class GhError(Exception):
    pass


@dataclass(frozen=True)
class Outcome:
    path: Path
    removed: bool
    reason: str | None = None

    def line(self) -> str:
        if self.removed:
            return f"{self.path}: removed"
        return f"{self.path}: kept: {self.reason}"


# Ignored directories every checkout rebuilds from its lockfiles. An ignored
# entry inside one of these is no reason to keep a worktree; any other ignored
# file, such as a local `.env`, is.
REBUILDABLE_DIRS = frozenset(
    {"node_modules", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
)


def _status(path: Path) -> str | None:
    # `matching` names the ignored path a pattern matched, such as
    # `tools/x/node_modules/`, where the default collapses it to `tools/`.
    result = _git(path, "status", "--porcelain", "--ignored=matching", check=False)
    if result.returncode != 0:
        return None
    return result.stdout


def _holds_work(status: str) -> bool:
    for line in status.splitlines():
        if not line.strip():
            continue
        if line.startswith("!! ") and REBUILDABLE_DIRS.intersection(line[3:].split("/")):
            continue
        return True
    return False


def _current_worktree(cwd: Path, worktrees: list[Worktree]) -> Path | None:
    resolved = cwd.resolve()
    for wt in worktrees:
        root = wt.path.resolve()
        if resolved == root or root in resolved.parents:
            return root
    return None


def gh_pr_status(branch: str, *, cwd: Path) -> str | None:
    result = subprocess.run(
        [
            "gh",
            "pr",
            "list",
            "--head",
            branch,
            "--state",
            "all",
            "--json",
            "state,createdAt,headRefOid",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise GhError(result.stderr.strip() or "gh pr list failed")
    try:
        items = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        return None
    if not isinstance(items, list):
        return None
    records = [item for item in items if isinstance(item, dict)]
    if not records:
        return None
    if any(item.get("state") == "OPEN" for item in records):
        return "OPEN"
    records.sort(key=lambda item: str(item.get("createdAt") or ""), reverse=True)
    newest = records[0]
    state = newest.get("state")
    if state == "CLOSED":
        return "CLOSED"
    if state != "MERGED":
        return None
    pr_head = newest.get("headRefOid")
    if not isinstance(pr_head, str) or not pr_head:
        return None
    local = _git(cwd, "rev-parse", f"refs/heads/{branch}", check=False)
    if local.returncode != 0:
        return None
    if local.stdout.strip() != pr_head:
        return "MOVED"
    return "MERGED"


def _keep_reason(
    wt: Worktree,
    path: Path,
    main: Path,
    current: Path | None,
    pr_status: Callable[[str], str | None],
) -> str | None:
    if path == main:
        return "main checkout"
    if current is not None and path == current:
        return "current"
    if wt.locked:
        return "locked"
    if wt.prunable or not path.exists():
        return "prunable"
    if wt.branch is None:
        return "no branch"
    state = pr_status(wt.branch)
    if state == "MOVED":
        return "branch tip moved"
    if state != "MERGED":
        return "no merged pull request"
    status = _status(path)
    if status is None:
        return "status unreadable"
    if _holds_work(status):
        return "holds changes or ignored files"
    return None


def prune_merged_worktrees(
    *,
    cwd: Path,
    pr_status: Callable[[str], str | None],
    dry_run: bool = False,
    report: Callable[[Outcome], None] = lambda outcome: None,
) -> list[Outcome]:
    # `report` sees each outcome as it is decided, so a later `gh` failure
    # cannot hide the removals that came before it.
    cwd = cwd.resolve()
    worktrees = _list_worktrees(cwd)
    if not worktrees:
        return []
    main = worktrees[0].path.resolve()
    current = _current_worktree(cwd, worktrees)
    outcomes: list[Outcome] = []
    for wt in worktrees:
        path = wt.path.resolve()
        try:
            reason = _keep_reason(wt, path, main, current, pr_status)
        except GhError as exc:
            report(Outcome(path=path, removed=False, reason=f"pull request lookup failed: {exc}"))
            raise
        if reason is None and not dry_run:
            result = _git(main, "worktree", "remove", str(path), check=False)
            if result.returncode != 0:
                error = result.stderr.strip() or f"git exited {result.returncode}"
                reason = f"remove failed: {error}"
        outcome = Outcome(path=path, removed=reason is None, reason=reason)
        report(outcome)
        outcomes.append(outcome)
    if not dry_run:
        _git(main, "worktree", "prune")
    return outcomes


HELP = """\
Usage:
  sdlc-tools prune-worktrees [--dry-run] [<repo>]

Remove git worktrees whose GitHub pull requests merged, then run
`git worktree prune`.

Arguments:
  <repo>     A path inside the repository to sweep. Default: the current
             directory.
  --dry-run  Print the same lines, then `dry run: no worktree removed`,
             and remove nothing.

Output:
  Text lines, not JSON, so this command has no --schema. One line per
  worktree, printed as it is decided:
    <path>: removed
    <path>: kept: <reason>
  <reason> names the rule that kept the worktree: main checkout, current,
  locked, prunable, no branch, no merged pull request, branch tip moved,
  holds changes or ignored files, status unreadable,
  remove failed: <git error>, or pull request lookup failed: <gh error>.
  The last reason is the line before an exit 1.

Exit codes:
  0  The sweep finished.
  1  A gh call, `git worktree list` or `git worktree prune` failed. The
     error is on stderr, after the lines already printed.
  2  Wrong call: an unknown option, or more than one <repo>.

Example:
  uv run --project "$T" sdlc-tools prune-worktrees --dry-run .
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""


def _parse(args: list[str]) -> tuple[bool, Path]:
    dry_run = False
    paths: list[str] = []
    for arg in args:
        if arg == "--dry-run":
            dry_run = True
        elif arg.startswith("-") and arg != "-":
            raise UsageError(
                f"prune-worktrees has no option {arg}",
                "run `sdlc-tools prune-worktrees --help` for its arguments",
            )
        else:
            paths.append(arg)
    if len(paths) > 1:
        raise UsageError(
            f"prune-worktrees takes one <repo>, got {len(paths)}: {' '.join(paths)}",
            "name one path inside the repository to sweep",
        )
    return dry_run, (Path(paths[0]).resolve() if paths else Path.cwd())


def run(args: list[str]) -> int:
    dry_run, cwd = _parse(args)
    try:
        prune_merged_worktrees(
            cwd=cwd,
            pr_status=lambda branch: gh_pr_status(branch, cwd=cwd),
            dry_run=dry_run,
            report=lambda outcome: print(outcome.line(), flush=True),
        )
    except GhError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        print((exc.stderr or "").strip() or f"{' '.join(exc.cmd)} failed", file=sys.stderr)
        return 1
    if dry_run:
        print("dry run: no worktree removed")
    return 0
