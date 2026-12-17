"""`sdlc-tools system-diff`: what a change touches, for a pull request's System diff.

It maps changed paths onto the repo's Feature Map and its overlay domains,
counts them per top-level directory, and lists the ones that look like
contracts or migrations. Every answer comes from paths and file names; the
command reads no diff hunk.
"""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path

from .bindings import Bindings, read_bindings
from .overlay import Loaded, _relative_file, changed_paths, glob_match, load
from .paths import inside_repo, symlink_on_path

FEATURE_MAP_ROW = "Feature map"
VERIFICATION_SKILL_ROW = "Verification skill"
# A row value that names no path.
_UNSET = ("unknown", "none", "n/a", "not adopted")
DEFAULT_PATTERNS: dict[str, tuple[str, ...]] = {
    "contracts": (
        "**/openapi*.yaml",
        "**/openapi*.yml",
        "**/openapi*.json",
        "**/swagger*.yaml",
        "**/swagger*.yml",
        "**/swagger*.json",
        "**/*.proto",
        "**/*.graphql",
    ),
    "migrations": (
        "**/migrations/**",
        "**/migrate/**",
        "**/alembic/versions/**",
        "**/*.sql",
        "**/schema.prisma",
    ),
}
_BACKTICKED = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_HEADING = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.MULTILINE)
_LINE_SUFFIX = re.compile(r":[0-9]+(?:[-:][0-9]+)?$")


# --- the Feature Map ----------------------------------------------------------


def _row_paths(value: str) -> list[str]:
    """The paths a bindings cell may name: its backticked tokens, else link targets, else text."""
    for pattern in (_BACKTICKED, _LINK):
        found = [token.strip() for token in pattern.findall(value)]
        if found:
            return found
    return [value.strip()]


def _feature_dirs(bindings: Bindings) -> tuple[list[str], str | None, str | None]:
    """`(candidate directories, source row, reason there is none)` from the bindings rows."""
    for label in (FEATURE_MAP_ROW, VERIFICATION_SKILL_ROW):
        value = bindings.value(label)
        if value is None:
            continue
        tokens = _row_paths(value)
        if not tokens[0] or tokens[0].lower() in _UNSET:
            if label == FEATURE_MAP_ROW:
                return [], None, f"`{label}` is `{tokens[0] or 'empty'}` in the Dev flow bindings"
            continue
        candidates = []
        for token in tokens:
            raw = token.replace("\\", "/")
            if label == VERIFICATION_SKILL_ROW:
                # The row names the skill's SKILL.md, or its directory.
                skill_dir = raw.rsplit("/", 1)[0] if raw.lower().endswith(".md") else raw
                raw = f"{skill_dir.rstrip('/')}/features"
            candidates.append(raw)
        return candidates, label, None
    return (
        [],
        None,
        f"the Dev flow bindings have no `{FEATURE_MAP_ROW}` or `{VERIFICATION_SKILL_ROW}` row",
    )


def _directory(root: Path, source: str | None, raw: str) -> tuple[str | None, str | None]:
    """`(path, reason it is not a usable directory)` for one candidate a row names."""
    path = _relative_file(raw.replace("\\", "/"))
    if path is None or not inside_repo(root, path):
        return path, f"`{source}` names `{raw}`, which is not a path inside the repository"
    if symlink_on_path(root, path):
        return path, f"`{source}` names `{path}`, which is or sits under a symlink"
    if not (root / path).is_dir():
        return path, f"`{source}` names `{path}`, which is not a directory"
    return path, None


def feature_map(root: Path, bindings: Bindings) -> dict[str, object]:
    """Where the repo's Feature Map is, or why `system-diff` reads none."""
    candidates, source, reason = _feature_dirs(bindings)
    path = None
    # A row may hold prose around its path, so the first token that is a
    # directory wins, and the first token's reason stands when none is.
    for raw in candidates:
        found, why = _directory(root, source, raw)
        if why is None:
            path, reason = found, None
            break
        reason = reason or why
    return {
        "present": reason is None,
        "path": path if reason is None else None,
        "source": source if reason is None else None,
        "reason": reason,
    }


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def _prose(text: str) -> str:
    """`text` without its fenced code blocks, whose lines are samples, not the map."""
    kept = []
    fence = None
    for line in text.splitlines():
        found = _FENCE.match(line)
        if fence is None:
            if found:
                fence = found.group(1)
            else:
                kept.append(line)
        elif (
            found
            and found.group(1)[0] == fence[0]
            and len(found.group(1)) >= len(fence)
            # A closing fence carries nothing after its markers; "```python" opens.
            and not line[found.end() :].strip()
        ):
            fence = None
    return "\n".join(kept)


def _claims(text: str) -> list[str]:
    """Every repo-relative path or glob a feature file names in backticks."""
    claims = []
    for token in _BACKTICKED.findall(text):
        token = _LINE_SUFFIX.sub("", token.strip())
        if not token or any(ch.isspace() for ch in token):
            continue
        normal = _relative_file(token.replace("\\", "/"))
        if normal is not None:
            # normpath drops the trailing slash a glob needs to cover its directory.
            claims.append(normal + "/" if token.endswith(("/", "\\")) else normal)
    return claims


def _claimed(claim: str, path: str) -> bool:
    """Whether `claim` names `path`, a directory above it, or a glob that matches it."""
    if any(ch in claim for ch in "*?"):
        return glob_match(claim, path)
    return path == claim or path.startswith(claim.rstrip("/") + "/")


def _feature_files(root: Path, directory: str, errors: list[dict[str, object]]) -> list[Path]:
    """Every `*.md` under the map, with each symlinked or unlistable directory reported."""
    files = []

    def unlistable(exc: OSError) -> None:
        # Without this, os.walk skips the directory and its feature files vanish silently.
        where = Path(exc.filename) if exc.filename else root / directory
        errors.append(
            {
                "path": where.relative_to(root).as_posix(),
                "line": None,
                "message": f"cannot list the feature map directory: {exc.strerror or exc}",
            }
        )

    for parent, dirnames, filenames in os.walk(root / directory, onerror=unlistable):
        for name in sorted(dirnames):
            try:
                linked = stat.S_ISLNK(os.lstat(Path(parent) / name).st_mode)
            except OSError:
                # A parent it can list but not enter; walking into it reports it.
                continue
            if linked:
                rel = (Path(parent) / name).relative_to(root).as_posix()
                errors.append(
                    {
                        "path": rel,
                        "line": None,
                        "message": "a directory in the feature map must not be a symlink",
                    }
                )
        # os.walk does not descend into a symlinked directory.
        files += [Path(parent) / name for name in filenames if name.endswith(".md")]
    return sorted(files)


def _features(
    root: Path, directory: str, paths: list[str], errors: list[dict[str, object]]
) -> list[dict[str, object]]:
    features = []
    for file in _feature_files(root, directory, errors):
        rel = file.relative_to(root).as_posix()
        if file.name.lower() == "readme.md":
            continue
        try:
            # pathlib's checks swallow or raise on a parent it cannot enter, by version.
            file.lstat()
        except OSError as exc:
            errors.append(
                {
                    "path": rel,
                    "line": None,
                    "message": f"cannot read the feature file: {exc.strerror or exc}",
                }
            )
            continue
        if symlink_on_path(root, rel):
            errors.append(
                {"path": rel, "line": None, "message": "a feature file must not be a symlink"}
            )
            continue
        if not file.is_file():
            continue
        try:
            text = _prose(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(
                {"path": rel, "line": None, "message": f"cannot read the feature file: {exc}"}
            )
            continue
        claims = _claims(text)
        matched = [path for path in paths if any(_claimed(claim, path) for claim in claims)]
        if matched:
            heading = _HEADING.search(text)
            name = heading.group(1) if heading else file.stem
            features.append({"name": name, "file": rel, "matched": matched})
    return features


# --- the result ---------------------------------------------------------------


def _pattern_list(loaded: Loaded, key: str, paths: list[str]) -> dict[str, object]:
    declared = loaded.system_diff.get(key)
    patterns = DEFAULT_PATTERNS[key] if declared is None else declared
    return {
        "source": "default" if declared is None else "overlay",
        "patterns": list(patterns),
        "matched": [path for path in paths if any(glob_match(p, path) for p in patterns)],
    }


def system_diff(root: Path, loaded: Loaded, paths: list[str]) -> dict[str, object]:
    errors = [problem.as_error() for problem in loaded.problems]
    where = feature_map(root, read_bindings(root))
    features = _features(root, str(where["path"]), paths, errors) if where["present"] else []
    domains = []
    for domain in loaded.domains:
        matched = [path for path in paths if any(glob_match(p, path) for p in domain.paths)]
        if matched:
            domains.append({"name": domain.name, "matched": matched})
    counts: dict[str, int] = {}
    for path in paths:
        area = path.split("/", 1)[0] if "/" in path else "."
        counts[area] = counts.get(area, 0) + 1
    mapped = {path for entry in (*features, *domains) for path in entry["matched"]}  # type: ignore[union-attr]
    return {
        "paths": paths,
        "featureMap": where,
        "features": features,
        "domains": domains,
        "areas": [{"name": name, "files": counts[name]} for name in sorted(counts)],
        "contracts": _pattern_list(loaded, "contracts", paths),
        "migrations": _pattern_list(loaded, "migrations", paths),
        "unmapped": [path for path in paths if path not in mapped],
        "errors": errors,
    }


HELP = """\
Usage:
  sdlc-tools system-diff [--diff <ref> [--committed]] [--] [<path>...]

Map changed paths onto the repo's Feature Map and overlay domains, count
them per top-level directory, and list the contracts and migrations among
them. It reads paths and file names only, never a diff hunk. The repo is
found from the current directory as `sdlc-tools bindings` finds it.

Arguments:
  <path>        A repo-relative path, as `git diff --name-only` prints it.
  --diff <ref>  Add every path changed against <ref>: `git diff <ref>...HEAD`,
                staged and unstaged changes, and untracked files.
  --committed   With --diff, add only the paths `git diff <ref>...HEAD`
                names: the commits on the head, without the working tree.
  --            End the options: every argument after it is a <path>, even
                one that starts with `-`.

The Feature Map is the directory the Dev flow bindings' `Feature map` row
names, else `features/` beside the skill the `Verification skill` row
names. Each *.md file under it is a feature, named by its first `# `
heading; README.md is the index and claims nothing. A feature claims a
changed path when it names, in backticks, that path, a directory above it,
or a glob that matches it. A trailing `:<line>` is dropped, a token that
holds a space claims nothing, and a fenced code block is not read.

`contracts` and `migrations` come from the overlay's `system_diff` key,
each list on its own, and `[]` turns a list off. A list the overlay
leaves out uses built-in globs:
  contracts   openapi*/swagger* .yaml .yml .json, *.proto, *.graphql
  migrations  migrations/, migrate/, alembic/versions/, *.sql, schema.prisma

Output:
  JSON on stdout:
    paths       the paths mapped, deduplicated and sorted
    featureMap  {present, path, source, reason}: `source` is the bindings
                row the path came from; `reason` says why none is read
    features    [{name, file, matched}]: each feature the change touches
    domains     [{name, matched}]: each overlay domain the change touches
    areas       [{name, files}]: files per top-level directory, `.` for
                the repo root
    contracts   {source, patterns, matched}: `source` is `overlay` or
                `default`. A default list is a guess by file name
    migrations  {source, patterns, matched}: the same
    unmapped    the paths no feature and no domain claims
    errors      [{path, line, message}]: every problem in the overlay, a
                why note, a feature file or a Feature Map directory that
                cannot be listed. The valid parts still map

Exit codes:
  0  Printed, with or without a Feature Map, an overlay or errors.
  1  A git call for --diff failed, such as an unknown <ref>.
  2  Wrong call: no <path> and no --diff, --committed without --diff, a
     path outside the repo, or an unknown option.

Example:
  uv run --project "$T" sdlc-tools system-diff src/billing/invoice.py
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

_STRINGS = {"type": "array", "items": {"type": "string"}}
_PATTERN_LIST = {
    "type": "object",
    "properties": {
        "source": {"enum": ["overlay", "default"]},
        "patterns": _STRINGS,
        "matched": _STRINGS,
    },
    "required": ["source", "patterns", "matched"],
    "additionalProperties": False,
}

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "paths": _STRINGS,
        "featureMap": {
            "type": "object",
            "properties": {
                "present": {"type": "boolean"},
                "path": {"type": ["string", "null"]},
                "source": {"enum": [FEATURE_MAP_ROW, VERIFICATION_SKILL_ROW, None]},
                "reason": {"type": ["string", "null"]},
            },
            "required": ["present", "path", "source", "reason"],
            "additionalProperties": False,
        },
        "features": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "file": {"type": "string"},
                    "matched": _STRINGS,
                },
                "required": ["name", "file", "matched"],
                "additionalProperties": False,
            },
        },
        "domains": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "matched": _STRINGS},
                "required": ["name", "matched"],
                "additionalProperties": False,
            },
        },
        "areas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "files": {"type": "integer"}},
                "required": ["name", "files"],
                "additionalProperties": False,
            },
        },
        "contracts": _PATTERN_LIST,
        "migrations": _PATTERN_LIST,
        "unmapped": _STRINGS,
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "line": {"type": ["integer", "null"]},
                    "message": {"type": "string"},
                },
                "required": ["path", "line", "message"],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "paths",
        "featureMap",
        "features",
        "domains",
        "areas",
        "contracts",
        "migrations",
        "unmapped",
        "errors",
    ],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    root, paths = changed_paths("system-diff", args, committed_flag=True)
    print(json.dumps(system_diff(root, load(root), paths), indent=2, ensure_ascii=False))
    return 0
