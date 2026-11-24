"""`sdlc-tools repo check`: a clean working tree, then `git fetch origin`."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .cliargs import parse
from .errors import ToolError

ALLOWED_UNTRACKED = ("docs/superpowers/specs/", "docs/superpowers/plans/", ".superpowers/")


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ToolError(f"git {' '.join(args)} failed: {detail}")
    return result


def changes(repo: Path) -> list[dict[str, str]]:
    out = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all").stdout
    entries = out.split("\0")
    found: list[dict[str, str]] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if not entry:
            continue
        status, path = entry[:2], entry[3:]
        if status[0] in "RC":
            i += 1  # the rename's source path follows
        if status == "??" and path.startswith(ALLOWED_UNTRACKED):
            continue
        found.append({"status": status, "path": path})
    return found


def check(repo: Path) -> dict[str, object]:
    dirty = changes(repo)
    if dirty:
        return {"clean": False, "changes": dirty, "fetched": False}
    _git(repo, "fetch", "origin")
    return {"clean": True, "changes": [], "fetched": True}


HELP = """\
Usage:
  sdlc-tools repo check [<repo>]

Check the working tree is clean, then run `git fetch origin`.

Arguments:
  <repo>  A path inside the repository. Default: the current directory.

Clean means no change and no untracked file, except untracked files under
docs/superpowers/specs/, docs/superpowers/plans/ and .superpowers/. A dirty
tree is not fetched.

Output:
  JSON on stdout:
    clean    true when the tree holds nothing but the allowed files
    changes  every offending path: {status, path}, status as
             `git status --porcelain` prints it (`??` is untracked)
    fetched  true once `git fetch origin` succeeded; false on a dirty tree

Exit codes:
  0  Printed. A dirty tree is `clean: false`, a stop for the human.
  1  `git status` or `git fetch origin` failed. The git error is on stderr.
  2  Wrong call: an unknown option, or more than one <repo>.

Example:
  uv run --project "$T" sdlc-tools repo check .
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "clean": {"type": "boolean"},
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"status": {"type": "string"}, "path": {"type": "string"}},
                "required": ["status", "path"],
                "additionalProperties": False,
            },
        },
        "fetched": {"type": "boolean"},
    },
    "required": ["clean", "changes", "fetched"],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    parsed = parse("repo check", args, optional=("repo",))
    repo = Path(parsed.positionals[0]).resolve() if parsed.positionals else Path.cwd()
    print(json.dumps(check(repo), indent=2))
    return 0
