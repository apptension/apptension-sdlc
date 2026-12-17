"""`sdlc-tools repo check`: a clean working tree, then `git fetch origin`."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path, PurePosixPath

from .bindings import read_bindings, repo_root
from .cliargs import parse
from .errors import ToolError

DEFAULT_WORKING_PATHS = ("docs/specs/", "docs/plans/")
_BACKTICK = re.compile(r"`([^`\n]+)`")
_TRACKED = re.compile(r"(?<!not\s)(?<!never\s)\btracked\b", re.IGNORECASE)


def _normalize_dir_prefix(raw: str) -> str | None:
    token = raw.strip().strip("`(),;")
    if (
        not token
        or "://" in token
        or any(ch in token for ch in "*?[]")
        or token.startswith(("/", "~"))
    ):
        return None
    while token.startswith("./"):
        token = token[2:]
    if not token or token in (".", ".."):
        return None
    parts = PurePosixPath(token).parts
    if not parts or any(part in ("..", "/") for part in parts):
        return None
    if "/" not in token and not token.startswith("."):
        return None
    return "/".join(parts) + "/"


def _extract_binding_paths_and_prose(raw: str) -> tuple[tuple[str, ...], str]:
    paths: list[str] = []
    has_backtick_paths = False

    def _take_backtick(match: re.Match[str]) -> str:
        nonlocal has_backtick_paths
        prefix = _normalize_dir_prefix(match.group(1))
        if prefix:
            has_backtick_paths = True
            if prefix not in paths:
                paths.append(prefix)
            return " "
        return match.group(0)

    remainder = _BACKTICK.sub(_take_backtick, raw)
    prose_tokens: list[str] = []
    for tok in remainder.split():
        prefix = _normalize_dir_prefix(tok)
        if prefix:
            if not has_backtick_paths and prefix not in paths:
                paths.append(prefix)
            continue
        if "://" in tok:
            continue
        prose_tokens.append(tok)
    return tuple(paths), " ".join(prose_tokens)


def allowed_untracked(repo: Path) -> tuple[str, ...]:
    bindings = read_bindings(repo_root(repo))
    raw = bindings.value("Specs and plans")
    if not raw or bindings.is_unknown("Specs and plans"):
        return DEFAULT_WORKING_PATHS
    paths, prose = _extract_binding_paths_and_prose(raw)
    if _TRACKED.search(prose):
        return ()
    return paths


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ToolError(f"git {' '.join(args)} failed: {detail}")
    return result


def changes(repo: Path) -> list[dict[str, str]]:
    out = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all").stdout
    allowed = allowed_untracked(repo)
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
        if status == "??" and path.startswith(allowed):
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
the repo's untracked `Specs and plans` binding paths, or `docs/specs/` and
`docs/plans/` when that binding is absent or `unknown`. A dirty tree is
not fetched.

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
