"""`sdlc-tools setup audit`: run every checklist entry's probe and print one JSON report."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .cliargs import parse
from .errors import ToolError, UsageError
from .github import gh_try
from .paths import inside_repo
from .tracker import origin_slug

if TYPE_CHECKING:
    from collections.abc import Callable

GITHUB_DEFAULT_LABELS = frozenset(
    {
        "bug",
        "documentation",
        "duplicate",
        "enhancement",
        "good first issue",
        "help wanted",
        "invalid",
        "question",
        "wontfix",
    }
)
STATES = ("present", "candidate", "missing", "unknown", "manual")
CHECKLIST_HINT = "pass the setup skill's checklist.json with --checklist <file>"


def default_checklist(module: Path) -> Path:
    """The checklist beside the skill: this file sits at `<skill>/tools/sdlc-tools/src/sdlc_tools/`."""
    return module.parents[4] / "checklist.json"


class ProbeUnknown(Exception):
    """A probe that could not run: the entry is `unknown`, with this reason."""


@dataclass
class Outcome:
    state: str
    evidence: list[Any] = field(default_factory=list)
    reason: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


def _hit(found: bool, evidence: list[Any], **detail: Any) -> Outcome:
    return Outcome("present" if found else "missing", evidence, None, detail)


def _as_list(value: object) -> list[str]:
    items = value if isinstance(value, list) else [value]
    if not all(isinstance(item, str) for item in items):
        raise ProbeUnknown(f"detect.in must be a path or a list of paths, got {value!r}")
    return items


def _in_git_dir(rel: Path) -> bool:
    """Whether `rel` is git metadata: a `.git` at any depth, a nested repository's included."""
    return ".git" in rel.parts


def _readable(root: Path, rel: str) -> bool:
    """Whether a probe may read `rel`: inside the repo and outside git metadata, both as
    written and once every symlink on it resolves."""
    if _in_git_dir(Path(rel)) or not inside_repo(root, rel):
        return False
    resolved = (root / rel).resolve().relative_to(root.resolve())
    return not _in_git_dir(resolved)


def _raise(error: OSError) -> None:
    raise error


# --- path --------------------------------------------------------------------

_BRACES = re.compile(r"\{([^{}]*)\}")


def expand_braces(pattern: str) -> list[str]:
    """`{a,b}c` → `ac`, `bc`. Unbalanced braces stay literal."""
    match = _BRACES.search(pattern)
    if not match:
        return [pattern]
    out: list[str] = []
    for alternative in match.group(1).split(","):
        for item in expand_braces(pattern[: match.start()] + alternative + pattern[match.end() :]):
            if item not in out:
                out.append(item)
    return out


def _probe_path(root: Path, detect: dict[str, Any]) -> Outcome:
    found: set[str] = set()
    for pattern in [p for raw in _as_list(detect.get("path")) for p in expand_braces(raw)]:
        for match in root.glob(pattern):
            rel = match.relative_to(root)
            if match.exists() and _readable(root, rel.as_posix()):
                found.add(rel.as_posix())
    return _hit(bool(found), sorted(found))


# --- matches and heading -------------------------------------------------------


def _files_under(root: Path, target: str) -> list[Path]:
    path = root / target
    if not _readable(root, target):
        return []
    if path.is_file():
        return [path]
    if not path.is_dir():
        return []
    files: list[Path] = []
    # A directory the walk cannot read fails the probe, never a silent partial scan.
    for current, dirs, names in os.walk(path, onerror=_raise):
        dirs[:] = [d for d in dirs if d != ".git"]
        files += [Path(current) / name for name in names if name != ".git"]
    return sorted(f for f in files if f.is_file() and _readable(root, str(f.relative_to(root))))


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="replace")


def _first_match_line(regex: re.Pattern[str], text: str) -> int | None:
    """The line of the earliest match: one inside a line, or one that spans lines."""
    per_line = next((n for n, line in enumerate(text.splitlines(), 1) if regex.search(line)), None)
    match = regex.search(text)
    spanning = None if match is None else text.count("\n", 0, match.start()) + 1
    found = [line for line in (per_line, spanning) if line is not None]
    return min(found) if found else None


def _targets(root: Path, detect: dict[str, Any]) -> list[Path]:
    seen: dict[Path, None] = {}
    for target in _as_list(detect.get("in")):
        for path in _files_under(root, target):
            seen.setdefault(path, None)
    return list(seen)


def _probe_matches(root: Path, detect: dict[str, Any]) -> Outcome:
    pattern = detect.get("matches")
    try:
        regex = re.compile(pattern if isinstance(pattern, str) else "")
    except re.error as exc:
        return Outcome("unknown", reason=f"detect.matches {pattern!r} is not a valid regex: {exc}")
    if not isinstance(pattern, str):
        raise ProbeUnknown("detect.matches must be a regular expression string")
    evidence = []
    for path in _targets(root, detect):
        line = _first_match_line(regex, _read(path))
        if line is not None:
            evidence.append({"path": path.relative_to(root).as_posix(), "line": line})
    evidence.sort(key=lambda item: item["path"])
    return _hit(bool(evidence), evidence)


def _probe_heading(root: Path, detect: dict[str, Any]) -> Outcome:
    heading = detect.get("heading")
    if not isinstance(heading, str):
        raise ProbeUnknown("detect.heading must be a string")
    evidence = []
    for target in _as_list(detect.get("in")):
        path = root / target
        if not (_readable(root, target) and path.is_file()):
            continue
        lines = _read(path).splitlines()
        line = next((n for n, text in enumerate(lines, 1) if text.rstrip() == heading), None)
        if line is not None:
            evidence.append({"path": Path(target).as_posix(), "line": line})
    return _hit(bool(evidence), evidence)


# --- labels and board ------------------------------------------------------------


_URL_HOST = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*://)?(?:[^@/]*@)?(?P<host>[^/:@]+)")


def _host(url: str) -> str:
    """The host of a remote URL, without the user, password or path a report must not echo."""
    match = _URL_HOST.match(url.strip())
    return match["host"] if match else "an unrecognised host"


def _owner_repo(root: Path) -> tuple[str, str]:
    # The configured URL, before any `insteadOf` rewrite: the GitHub identity.
    result = subprocess.run(
        ["git", "config", "--get", "remote.origin.url"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    url = result.stdout.strip()
    if result.returncode != 0 or not url:
        raise ProbeUnknown("this repo has no `origin` remote, so there is no GitHub repo to ask")
    slug = origin_slug(url)
    if slug is None:
        raise ProbeUnknown(f"the `origin` remote is on {_host(url)}, not github.com")
    return slug


def _gh_json(*args: str) -> Any:
    result = gh_try(*args)
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        raise ProbeUnknown(
            lines[0] if lines else f"gh {args[0]} {args[1]} exited {result.returncode}"
        )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeUnknown(f"gh {args[0]} {args[1]} printed no JSON: {exc}") from exc


def _repo_labels(root: Path) -> list[str]:
    owner, repo = _owner_repo(root)
    data = _gh_json(
        "label", "list", "--repo", f"{owner}/{repo}", "--limit", "1000", "--json", "name"
    )
    return [item["name"] for item in data if isinstance(item, dict) and "name" in item]


def _probe_labels(root: Path, detect: dict[str, Any]) -> Outcome:
    min_count = detect.get("min_count")
    if min_count is not None and (type(min_count) is not int or min_count < 0):
        raise ProbeUnknown(f"detect.min_count must be a whole number, got {min_count!r}")
    names = _repo_labels(root)
    if min_count is not None:
        counted = sorted({n for n in names if n.lower() not in GITHUB_DEFAULT_LABELS})
        detail = {"counted": counted, "minCount": min_count, "missingLabels": []}
        return _hit(len(counted) >= min_count, counted, **detail)
    by_lower = {n.lower(): n for n in names}
    wanted = [w for w in detect.get("labels") or [] if isinstance(w, str)]
    absent = [w for w in wanted if w.lower() not in by_lower]
    found = [by_lower[w.lower()] for w in wanted if w.lower() in by_lower]
    return _hit(not absent, found, counted=[], minCount=None, missingLabels=absent)


def _probe_board(root: Path, detect: dict[str, Any]) -> Outcome:
    owner, _ = _owner_repo(root)
    data = _gh_json("project", "list", "--owner", owner, "--format", "json", "--limit", "100")
    projects = data.get("projects") if isinstance(data, dict) else None
    projects = [p for p in projects or [] if isinstance(p, dict)]
    total = data.get("totalCount") if isinstance(data, dict) else None
    evidence = [{"number": p.get("number"), "title": p.get("title")} for p in projects]
    return _hit(bool(projects) or (type(total) is int and total >= 1), evidence)


# --- left to the model ------------------------------------------------------------

# Kinds whose check the setup skill runs by hand, from the reference named here: what they
# judge (package managers, their settings and workspaces) does not reduce to file probes.
MANUAL: dict[str, str] = {
    "release_age": "left to the model: run the Check in the setup skill's references/release-age.md",
}


def _manual(kind: str) -> Callable[[Path, dict[str, Any]], Outcome]:
    def probe(root: Path, detect: dict[str, Any]) -> Outcome:
        return Outcome("manual", reason=MANUAL[kind])

    return probe


PROBES: dict[str, Callable[[Path, dict[str, Any]], Outcome]] = {
    "path": _probe_path,
    "matches": _probe_matches,
    "heading": _probe_heading,
    "labels": _probe_labels,
    "board": _probe_board,
    **{kind: _manual(kind) for kind in MANUAL},
}


# --- the report --------------------------------------------------------------------


def _run_probe(root: Path, detect: object) -> Outcome:
    kind = detect.get("kind") if isinstance(detect, dict) else None
    if not isinstance(kind, str):
        return Outcome("unknown", reason="the entry has no detect.kind")
    probe = PROBES.get(kind)
    if probe is None:
        return Outcome(
            "unknown",
            reason=f"probe kind {kind} is unknown to this sdlc-tools; update the apptension-sdlc plugin",
        )
    try:
        return probe(root, detect)  # type: ignore[arg-type]
    except UsageError:
        raise
    except ProbeUnknown as exc:
        return Outcome("unknown", reason=str(exc))
    except Exception as exc:  # noqa: BLE001 - one probe never sinks the report
        return Outcome("unknown", reason=f"the {kind} probe failed: {type(exc).__name__}: {exc}")


def _flags(item: dict[str, Any]) -> dict[str, bool]:
    return {
        "confirm": item.get("confirm") is True,
        "writes": item.get("writes") is True,
        "optional": item.get("optional") is True,
        "guestFilable": item.get("guest_filable") is not False,
    }


def _entry(root: Path, item: dict[str, Any]) -> dict[str, Any]:
    detect = item.get("detect")
    outcome = _run_probe(root, detect)
    flags = _flags(item)
    state = "candidate" if flags["confirm"] and outcome.state == "present" else outcome.state
    kind = detect.get("kind") if isinstance(detect, dict) else None
    return {
        "id": str(item.get("id", "")),
        "label": str(item.get("label", "")),
        "area": str(item.get("area", "")),
        "source": str(item.get("source", "")),
        "kind": kind if isinstance(kind, str) else None,
        "state": state,
        "flags": flags,
        "evidence": outcome.evidence,
        "reason": outcome.reason,
        "detail": outcome.detail,
    }


def _summary(entries: list[dict[str, Any]]) -> tuple[dict[str, int], dict[str, Any]]:
    counts = {state: 0 for state in STATES}
    for item in entries:
        counts[item["state"]] += 1
    required = [item for item in entries if not item["flags"]["optional"]]
    unknown = sum(1 for item in required if item["state"] == "unknown")
    escalation = {
        "nonOptional": len(required),
        "unknownNonOptional": unknown,
        "overHalfUnknown": unknown > len(required) / 2,
    }
    return counts, escalation


def audit(root: Path, checklist_path: Path, checklist: dict[str, Any]) -> dict[str, Any]:
    entries = [_entry(root, item) for item in checklist["entries"]]
    counts, escalation = _summary(entries)
    version = checklist.get("version")
    return {
        "repo": str(root),
        "checklist": str(checklist_path),
        "checklistVersion": version if type(version) is int else None,
        "entries": entries,
        "counts": counts,
        "escalation": escalation,
    }


def _load_checklist(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise UsageError(f"setup audit: checklist {path} does not exist", CHECKLIST_HINT)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise UsageError(
            f"setup audit: cannot read checklist {path}: {exc.strerror or exc}",
            f"make the file readable, or {CHECKLIST_HINT}",
        ) from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise UsageError(
            f"setup audit: checklist {path} is not JSON: {exc}", CHECKLIST_HINT
        ) from exc
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise UsageError(
            f"setup audit: checklist {path} has no `entries` list of objects", CHECKLIST_HINT
        )
    return data


def _top_level(start: Path) -> Path:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=start,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        if not start.is_dir():
            raise UsageError(
                f"setup audit: {start} is not a directory", "pass a path inside the repository"
            ) from exc
        raise ToolError("git is not installed") from exc
    except NotADirectoryError as exc:
        raise UsageError(
            f"setup audit: {start} is not a directory", "pass a path inside the repository"
        ) from exc
    if result.returncode != 0:
        raise UsageError(
            f"setup audit: {start} is not inside a git repository",
            "run it from the repository root, or pass a path inside the repository",
        )
    return Path(result.stdout.strip()).resolve()


HELP = """\
Usage:
  sdlc-tools setup audit [--checklist <file>] [<repo>]

Run every entry's `detect` probe from the setup skill's checklist.json
against a repository, and print one report. Read-only.

Arguments:
  <repo>              A path inside the repository. Default: the current
                      directory. The audit runs at its git top level.
  --checklist <file>  The checklist. Default: checklist.json beside the
                      setup skill that bundles this tool.

Probes, by detect.kind (all read the working tree, never a .git at any depth):
  path         Glob detect.path from the top level, after `{a,b}` brace
               expansion. `*` stays in one directory; `**` crosses them.
               A symlink out of the repository does not count.
  matches      Python regex detect.matches over each file in detect.in (a
               path or a list; a directory means every file under it).
               Missing paths are skipped.
  heading      A line in a detect.in file equal to detect.heading.
  labels       The `origin` repo's GitHub labels, through gh. With
               min_count: N labels outside GitHub's nine defaults. Without:
               every label in detect.labels, case-insensitively.
  board        A GitHub project under the `origin` owner, through gh.
  release_age  Not probed: the entry is `manual`, and the setup skill runs
               the Check in references/release-age.md by hand.

States:
  present         The probe found it.
  candidate       The probe found it on an entry with `confirm: true`. A
                  human confirms it.
  missing         The probe ran and found nothing.
  unknown         The probe could not run: no `origin`, gh failed, an
                  invalid regex, an unreadable file, a kind this version
                  does not know. `reason` says which.
  manual          Not probed here: the skill runs this kind's check by hand
                  from the reference `reason` names. Not an unknown.

Output:
  JSON on stdout:
    repo, checklist   absolute paths
    checklistVersion  the checklist's `version`
    entries           one per checklist entry, in order: id, label, area,
                      source, kind, state, flags {confirm, writes,
                      optional, guestFilable}, evidence (every hit, never
                      capped), reason (why, when unknown), detail (labels:
                      counted, minCount, missingLabels)
    counts            entries per state
    escalation        nonOptional, unknownNonOptional, and overHalfUnknown:
                      more than half the non-optional entries are unknown.
                      It counts every entry: no probe knows whether an
                      entry's precondition, such as the tracker, holds

Exit codes:
  0  Printed. Every state, unknown included, is in the report.
  1  git is not installed.
  2  Wrong call: <repo> is not in a git repository, or the checklist is
     missing, not JSON, or has no `entries` list.

Example:
  uv run --project "$T" sdlc-tools setup audit --checklist "$CHECKLIST" .
  $CHECKLIST is checklist.json beside the setup skill's SKILL.md, and $T
  is tools/sdlc-tools beside it.
"""

_STRING_LIST = {"type": "array", "items": {"type": "string"}}
_EVIDENCE_SCHEMA = {
    "anyOf": [
        {"type": "string"},
        {
            "type": "object",
            "properties": {"path": {"type": "string"}, "line": {"type": "integer"}},
            "required": ["path", "line"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "number": {"type": ["integer", "null"]},
                "title": {"type": ["string", "null"]},
            },
            "required": ["number", "title"],
            "additionalProperties": False,
        },
    ]
}
_ENTRY_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "label": {"type": "string"},
        "area": {"type": "string"},
        "source": {"type": "string"},
        "kind": {"type": ["string", "null"]},
        "state": {"enum": list(STATES)},
        "flags": {
            "type": "object",
            "properties": {
                name: {"type": "boolean"}
                for name in ("confirm", "writes", "optional", "guestFilable")
            },
            "required": ["confirm", "writes", "optional", "guestFilable"],
            "additionalProperties": False,
        },
        "evidence": {"type": "array", "items": _EVIDENCE_SCHEMA},
        "reason": {"type": ["string", "null"]},
        "detail": {
            "type": "object",
            "properties": {
                "counted": _STRING_LIST,
                "minCount": {"type": ["integer", "null"]},
                "missingLabels": _STRING_LIST,
            },
            "additionalProperties": False,
        },
    },
    "required": [
        "id",
        "label",
        "area",
        "source",
        "kind",
        "state",
        "flags",
        "evidence",
        "reason",
        "detail",
    ],
    "additionalProperties": False,
}
_COUNT_NAMES = STATES

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "repo": {"type": "string"},
        "checklist": {"type": "string"},
        "checklistVersion": {"type": ["integer", "null"]},
        "entries": {"type": "array", "items": _ENTRY_SCHEMA},
        "counts": {
            "type": "object",
            "properties": {name: {"type": "integer"} for name in _COUNT_NAMES},
            "required": list(_COUNT_NAMES),
            "additionalProperties": False,
        },
        "escalation": {
            "type": "object",
            "properties": {
                "nonOptional": {"type": "integer"},
                "unknownNonOptional": {"type": "integer"},
                "overHalfUnknown": {"type": "boolean"},
            },
            "required": ["nonOptional", "unknownNonOptional", "overHalfUnknown"],
            "additionalProperties": False,
        },
    },
    "required": ["repo", "checklist", "checklistVersion", "entries", "counts", "escalation"],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    parsed = parse("setup audit", args, optional=("repo",), options=("--checklist",))
    root = _top_level(Path(parsed.positionals[0] if parsed.positionals else ".").resolve())
    raw = parsed.options.get("--checklist")
    checklist_path = Path(raw).resolve() if raw else default_checklist(Path(__file__).resolve())
    checklist = _load_checklist(checklist_path)
    print(json.dumps(audit(root, checklist_path, checklist), indent=2))
    return 0
