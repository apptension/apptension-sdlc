"""Repo-relative path checks shared by the overlay, inspect and install-record.

Also how a hint names this tool: run through uv from its own project, since the
`sdlc-tools` script lives in that project's environment and is on no caller's PATH.
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path

# The project holding pyproject.toml: src/sdlc_tools/paths.py is three levels below it.
TOOL_ROOT = Path(__file__).resolve().parents[2]


def self_command(*args: str) -> str:
    """A shell command line that runs `sdlc-tools <args>` from any directory."""
    return shlex.join(["uv", "run", "--project", str(TOOL_ROOT), "sdlc-tools", *args])


def inside_repo(root: Path, rel: str) -> bool:
    """Whether `root / rel`, with every symlink resolved, stays inside `root`."""
    try:
        (root / rel).resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return False
    return True


def symlink_on_path(root: Path, rel: str) -> bool:
    """Whether `rel`, or any directory between `root` and it, is a symlink."""
    current = root
    for part in Path(rel).parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def is_version_1(value: object) -> bool:
    """Whether a parsed `version` is the integer 1. `True` equals 1 in Python and is refused."""
    return type(value) is int and value == 1


def present_but_not(root: Path, rel: str, kind: str) -> bool:
    """Whether `rel` exists, as a dangling symlink too, but is not a `kind` ("file" or "dir")."""
    path = root / rel
    if not os.path.lexists(path):
        return False
    return not (path.is_file() if kind == "file" else path.is_dir())
