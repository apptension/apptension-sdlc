"""`sdlc-tools install-record`: record installed files in `.ai/sdlc/installed.json`.

A setup skill that copies a file into a repo records its plugin version and
SHA-256 here, so `sdlc-tools inspect` can tell a current copy from one that
was edited, deleted or installed by an older release.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
from pathlib import Path

from . import jsontext
from .bindings import repo_root
from .cliargs import parse
from .errors import ToolError, UsageError
from .paths import inside_repo, is_version_1, present_but_not, symlink_on_path
from .provenance import PLUGIN, plugin_version

INSTALLED_PATH = ".ai/sdlc/installed.json"
_ENTRY_KEYS = ("plugin", "version", "sha256")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _normalised_relative(path: str) -> bool:
    normal = posixpath.normpath(path)
    return (
        not path.startswith("/")
        and normal not in (".", "..")
        and not normal.startswith("../")
        and normal == path
    )


def read_installed(repo: Path) -> tuple[dict[str, dict[str, str]] | None, list[str]]:
    """`(assets, problems)` from the repo's installed.json.

    Assets is empty when the file is absent, and None when the file is
    malformed as a whole. A malformed entry is a problem and is left out.
    """
    file = repo / INSTALLED_PATH
    if present_but_not(repo, INSTALLED_PATH, "file"):
        return None, [f"{INSTALLED_PATH} must be a file, not a directory or a broken link"]
    if not file.is_file():
        return {}, []
    if not inside_repo(repo, INSTALLED_PATH):
        return None, [f"{INSTALLED_PATH} must be a file inside the repo, not a link out of it"]
    try:
        data = jsontext.loads(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return None, [f"{INSTALLED_PATH} is not valid JSON: {exc}"]
    if not isinstance(data, dict) or not is_version_1(data.get("version")):
        return None, [f'{INSTALLED_PATH} must be an object with "version": 1']
    assets = data.get("assets")
    if not isinstance(assets, dict):
        return None, [f'{INSTALLED_PATH} must hold "assets": an object of path to entry']
    valid: dict[str, dict[str, str]] = {}
    problems = []
    for path, entry in assets.items():
        if not _normalised_relative(path):
            problems.append(f"{INSTALLED_PATH}: `{path}` is not a normalised repo-relative path")
        elif not isinstance(entry, dict) or not all(
            isinstance(entry.get(key), str) and entry[key] for key in _ENTRY_KEYS
        ):
            problems.append(
                f"{INSTALLED_PATH}: `{path}` needs string plugin, version and sha256 fields"
            )
        elif not _SHA256.fullmatch(entry["sha256"]):
            problems.append(
                f"{INSTALLED_PATH}: `{path}` has a sha256 that is not 64 lowercase hex characters"
            )
        else:
            valid[path] = {key: entry[key] for key in _ENTRY_KEYS}
    return valid, problems


def _repo_path(root: Path, raw: str) -> str:
    hint = "pass a file inside the repository, relative to its root"
    candidate = Path(raw) if Path(raw).is_absolute() else root / raw
    try:
        relative = candidate.resolve().relative_to(root.resolve())
    except ValueError:
        raise UsageError(f"install-record: {raw} is outside the repository", hint) from None
    if not candidate.is_file():
        raise UsageError(f"install-record: {raw} is not a file", hint)
    return relative.as_posix()


HELP = f"""\
Usage:
  sdlc-tools install-record <path>...

Record each installed file in {INSTALLED_PATH}, so `sdlc-tools inspect`
can report it as current, outdated, modified or missing. Each entry is the
file's apptension-sdlc version and SHA-256; an existing entry is replaced
and every other entry kept. The file is written with sorted keys and
2-space indentation, creating .ai/sdlc/ when needed. Run it after
installing the files, from inside the repository.

Arguments:
  <path>  A file to record, relative to the repository root, or absolute
          inside it. The repo is found as `sdlc-tools bindings` finds it.

Output:
  JSON on stdout:
    file      {INSTALLED_PATH}
    recorded  [{{path, version, sha256}}]: each path recorded, as written

Exit codes:
  0  Recorded.
  1  The existing {INSTALLED_PATH} is malformed, or cannot be
     written. Fix or delete it, then run again.
  2  Wrong call: no <path>, a path that is not a file, or a path outside
     the repository. Nothing is written.

Example:
  uv run --project "$T" sdlc-tools install-record .github/workflows/ci.yml
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "file": {"const": INSTALLED_PATH},
        "recorded": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "version": {"type": "string"},
                    "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                },
                "required": ["path", "version", "sha256"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["file", "recorded"],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    parsed = parse("install-record", args, required=("path",), variadic=True)
    root = repo_root(Path.cwd())
    paths = [_repo_path(root, raw) for raw in parsed.positionals]
    hint = "keep the recorded files and .ai/sdlc/ inside the repository, not behind a symlink"
    for path in [*paths, INSTALLED_PATH]:
        if not inside_repo(root, path):
            raise UsageError(f"install-record: {path} resolves outside the repository", hint)
    if symlink_on_path(root, INSTALLED_PATH):
        raise UsageError(
            f"install-record: {INSTALLED_PATH} or a directory above it is a symlink", hint
        )
    installed, problems = read_installed(root)
    if installed is None or problems:
        raise ToolError("; ".join(problems))
    version = plugin_version(Path(__file__).resolve().parent)
    recorded = []
    for path in dict.fromkeys(paths):
        digest = hashlib.sha256((root / path).read_bytes()).hexdigest()
        installed[path] = {"plugin": PLUGIN, "version": version, "sha256": digest}
        recorded.append({"path": path, "version": version, "sha256": digest})
    target = root / INSTALLED_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps({"version": 1, "assets": installed}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise ToolError(f"cannot write {INSTALLED_PATH}: {exc}") from exc
    print(json.dumps({"file": INSTALLED_PATH, "recorded": recorded}, indent=2))
    return 0
