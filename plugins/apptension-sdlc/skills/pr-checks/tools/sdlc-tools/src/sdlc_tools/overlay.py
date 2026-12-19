"""The client overlay and why notes, and `sdlc-tools overlay match`.

A repo may hold an overlay at `.ai/sdlc/overlay.yaml`, which names its
domains, protected paths, extra preflight checks, pull-request sections,
System diff patterns, auto-merge policy, generated files and guardrail
hooks, and decision records ("why notes")
at `.ai/sdlc/why/<id>.md`. `load` reads both and reports every problem it
finds; `overlay match` tells a skill which of them apply to a set of changed
paths.
"""

from __future__ import annotations

import datetime
import json
import posixpath
import re
import subprocess
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .bindings import repo_root
from .cliargs import parse
from .errors import ToolError, UsageError
from .paths import inside_repo, is_version_1, present_but_not
from .yamlish import Mapping, Sequence, YamlError, split_front_matter
from .yamlish import parse as parse_yaml

OVERLAY_PATH = ".ai/sdlc/overlay.yaml"
WHY_DIR = ".ai/sdlc/why"
ID = re.compile(r"[a-z0-9][a-z0-9-]*")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
STATUSES = ("accepted", "superseded")
SYSTEM_DIFF_KEYS = ("contracts", "migrations")
AUTO_MERGE_KEYS = (
    "ceiling",
    "max_files",
    "max_lines",
    "blocked_types",
    "never",
    "watch",
    "criteria_check",
    "block_breaking",
    "block_binary",
    "test_files",
)
AUTO_MERGE_CEILINGS = ("composes", "extends")
DEFAULT_AUTO_MERGE_CEILING = "composes"
DEFAULT_AUTO_MERGE_MAX_FILES = 10
DEFAULT_AUTO_MERGE_MAX_LINES = 400
DEFAULT_AUTO_MERGE_BLOCKED_TYPES = ("feat",)
AUTO_MERGE_CRITERIA_CHECKS = ("required", "off")
DEFAULT_AUTO_MERGE_CRITERIA_CHECK = "required"
DEFAULT_AUTO_MERGE_BLOCK_BREAKING = True
DEFAULT_AUTO_MERGE_BLOCK_BINARY = False
HOOKS_KEYS = ("guard", "context")
REVIEW_KEYS = ("reviewers",)
EVIDENCE_KEYS = ("verification", "review")
EVIDENCE_VERIFICATION_KEYS = ("heading", "command", "phases")
EVIDENCE_PHASE_KEYS = ("name", "command", "blocks", "after")
EVIDENCE_REVIEW_KEYS = ("heading", "block_label", "skip_authors", "blocks", "after", "tracks")
EVIDENCE_GATES = ("publish", "merge")
DEFAULT_EVIDENCE_GATE = "publish"
EVIDENCE_TRACKS = ("micro", "direct", "design")
DEFAULT_EVIDENCE_REVIEW_TRACKS = ("direct", "design")
DEFAULT_EVIDENCE_HEADING = "Verification"
_COMMIT_TYPE = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]*")


# --- globs -------------------------------------------------------------------


@cache
def _segment(pattern: str) -> re.Pattern[str]:
    parts = []
    for ch in pattern:
        if ch == "*":
            parts.append("[^/]*")
        elif ch == "?":
            parts.append("[^/]")
        else:
            parts.append(re.escape(ch))
    return re.compile("".join(parts))


@cache
def _segments(pattern: str) -> tuple[str, ...]:
    pattern = pattern.strip()
    if pattern.endswith("/"):
        pattern += "**"
    segments = [part for part in pattern.split("/") if part and part != "."]
    return tuple("*" if "**" in part and part != "**" else part for part in segments)


def glob_match(pattern: str, path: str) -> bool:
    """Whether the repo-relative POSIX `path` matches `pattern`, anchored at the root.

    `**` matches zero or more whole segments, `*` any characters within one
    segment and `?` one character. A pattern ending in `/` matches
    everything under that directory. Every other character, brackets
    included, matches itself.
    """
    pattern_parts = _segments(pattern)
    path_parts = tuple(part for part in path.split("/") if part)

    @cache
    def match(p: int, s: int) -> bool:
        if p == len(pattern_parts):
            return s == len(path_parts)
        if pattern_parts[p] == "**":
            return any(match(p + 1, next_s) for next_s in range(s, len(path_parts) + 1))
        if s == len(path_parts):
            return False
        return bool(_segment(pattern_parts[p]).fullmatch(path_parts[s])) and match(p + 1, s + 1)

    return match(0, 0)


def _matched(patterns: Iterable[str], paths: Iterable[str]) -> list[str]:
    patterns = tuple(patterns)
    return sorted(path for path in paths if any(glob_match(p, path) for p in patterns))


# --- the loaded overlay -------------------------------------------------------


@dataclass(frozen=True)
class Problem:
    check: str  # overlay, why or links
    path: str
    line: int | None
    message: str

    def as_error(self) -> dict[str, object]:
        return {"path": self.path, "line": self.line, "message": self.message}


@dataclass(frozen=True)
class Domain:
    name: str
    paths: tuple[str, ...]
    brief: str | None
    why: tuple[str, ...]


@dataclass(frozen=True)
class Protected:
    path: str
    why: str | None


@dataclass(frozen=True)
class Note:
    id: str
    file: str
    title: str
    status: str
    paths: tuple[str, ...]
    reopen_when: str


@dataclass(frozen=True)
class AutoMerge:
    declared: bool = False
    ceiling: str = DEFAULT_AUTO_MERGE_CEILING
    max_files: int = DEFAULT_AUTO_MERGE_MAX_FILES
    max_lines: int = DEFAULT_AUTO_MERGE_MAX_LINES
    blocked_types: tuple[str, ...] = DEFAULT_AUTO_MERGE_BLOCKED_TYPES
    never: tuple[Protected, ...] = ()
    watch: str | None = None
    criteria_check: str = DEFAULT_AUTO_MERGE_CRITERIA_CHECK
    block_breaking: bool = DEFAULT_AUTO_MERGE_BLOCK_BREAKING
    block_binary: bool = DEFAULT_AUTO_MERGE_BLOCK_BINARY
    test_files: tuple[str, ...] = ()

    def as_json(self) -> dict[str, object]:
        return {
            "declared": self.declared,
            "ceiling": self.ceiling,
            "maxFiles": self.max_files,
            "maxLines": self.max_lines,
            "blockedTypes": list(self.blocked_types),
            "never": [{"path": entry.path, "why": entry.why} for entry in self.never],
            "watch": self.watch,
            "criteriaCheck": self.criteria_check,
            "blockBreaking": self.block_breaking,
            "blockBinary": self.block_binary,
            "testFiles": list(self.test_files),
        }


@dataclass(frozen=True)
class Hooks:
    """Which guardrail hooks the repo turned on. Both stay off by default."""

    guard: bool = False
    context: bool = False

    def as_json(self) -> dict[str, bool]:
        return {"guard": self.guard, "context": self.context}


@dataclass(frozen=True)
class Generated:
    path: str
    regenerate: str | None


@dataclass(frozen=True)
class Reviewer:
    login: str
    check: str | None = None

    def as_json(self) -> dict[str, object]:
        return {"login": self.login, "check": self.check}


@dataclass(frozen=True)
class Review:
    declared: bool = False
    reviewers: tuple[Reviewer, ...] = ()

    def as_json(self) -> dict[str, object]:
        return {
            "declared": self.declared,
            "reviewers": [entry.as_json() for entry in self.reviewers],
        }


@dataclass(frozen=True)
class EvidencePhase:
    name: str
    command: str
    blocks: str = DEFAULT_EVIDENCE_GATE
    after: str | None = None

    def as_json(self) -> dict[str, str | None]:
        return {
            "name": self.name,
            "command": self.command,
            "blocks": self.blocks,
            "after": self.after,
        }


@dataclass(frozen=True)
class EvidenceVerification:
    heading: str = DEFAULT_EVIDENCE_HEADING
    command: str | None = None
    phases: tuple[EvidencePhase, ...] = ()

    def as_json(self) -> dict[str, object]:
        return {
            "heading": self.heading,
            "command": self.command,
            "phases": [phase.as_json() for phase in self.phases],
        }


@dataclass(frozen=True)
class EvidenceReview:
    heading: str = DEFAULT_EVIDENCE_HEADING
    block_label: str | None = None
    skip_authors: tuple[str, ...] = ()
    blocks: str = DEFAULT_EVIDENCE_GATE
    after: str | None = None
    tracks: tuple[str, ...] = DEFAULT_EVIDENCE_REVIEW_TRACKS

    def as_json(self) -> dict[str, object]:
        return {
            "heading": self.heading,
            "blockLabel": self.block_label,
            "skipAuthors": list(self.skip_authors),
            "blocks": self.blocks,
            "after": self.after,
            "tracks": list(self.tracks),
        }


@dataclass(frozen=True)
class EvidenceConfig:
    declared: bool = False
    verification: EvidenceVerification = field(default_factory=EvidenceVerification)
    review: EvidenceReview = field(default_factory=EvidenceReview)

    def as_json(self) -> dict[str, object]:
        return {
            "declared": self.declared,
            "verification": self.verification.as_json(),
            "review": self.review.as_json(),
        }


@dataclass
class Loaded:
    present: bool = False
    domains: list[Domain] = field(default_factory=list)
    protected: list[Protected] = field(default_factory=list)
    preflight: list[dict[str, str]] = field(default_factory=list)
    pr_sections: list[dict[str, str | None]] = field(default_factory=list)
    # The `system_diff` lists the overlay declares, by key. An absent key
    # leaves `sdlc-tools system-diff` on its built-in patterns.
    system_diff: dict[str, tuple[str, ...]] = field(default_factory=dict)
    auto_merge: AutoMerge = field(default_factory=AutoMerge)
    hooks: Hooks = field(default_factory=Hooks)
    generated: list[Generated] = field(default_factory=list)
    review: Review = field(default_factory=Review)
    review_problems: list[Problem] = field(default_factory=list)
    evidence: EvidenceConfig = field(default_factory=EvidenceConfig)
    evidence_problems: list[Problem] = field(default_factory=list)
    notes: dict[str, Note] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)


class _Checker:
    """Records the problems and warnings of one file under one check."""

    def __init__(
        self,
        check: str,
        path: str,
        problems: list[Problem],
        warnings: list[Problem] | None = None,
    ) -> None:
        self.check = check
        self.path = path
        self.problems = problems
        self.warnings = warnings if warnings is not None else []

    def add(self, line: int | None, message: str, check: str | None = None) -> None:
        self.problems.append(Problem(check or self.check, self.path, line, message))

    def warn(self, line: int | None, message: str, check: str | None = None) -> None:
        self.warnings.append(Problem(check or self.check, self.path, line, message))


def _damerau_levenshtein(a: str, b: str) -> int:
    """True Damerau-Levenshtein distance between `a` and `b`."""
    len_a, len_b = len(a), len(b)
    max_dist = len_a + len_b
    table = [[0] * (len_b + 2) for _ in range(len_a + 2)]
    table[0][0] = max_dist
    for i in range(len_a + 1):
        table[i + 1][0] = max_dist
        table[i + 1][1] = i
    for j in range(len_b + 1):
        table[0][j + 1] = max_dist
        table[1][j + 1] = j
    last_row: dict[str, int] = {}
    for i in range(1, len_a + 1):
        last_col = 0
        for j in range(1, len_b + 1):
            prev_i = last_row.get(b[j - 1], 0)
            prev_j = last_col
            cost = 0 if a[i - 1] == b[j - 1] else 1
            if cost == 0:
                last_col = j
            table[i + 1][j + 1] = min(
                table[i][j] + cost,
                table[i + 1][j] + 1,
                table[i][j + 1] + 1,
                table[prev_i][prev_j] + (i - prev_i - 1) + 1 + (j - prev_j - 1),
            )
        last_row[a[i - 1]] = i
    return table[len_a + 1][len_b + 1]


def _near_miss(key: str, allowed: tuple[str, ...]) -> str | None:
    """The closest allowed key within case-insensitive distance 2 and under half its length."""
    lower = key.lower()
    best: tuple[int, int, str] | None = None
    for index, known in enumerate(allowed):
        distance = _damerau_levenshtein(lower, known.lower())
        if distance <= 2 and distance * 2 < len(known):
            candidate = (distance, index, known)
            if best is None or candidate < best:
                best = candidate
    return best[2] if best is not None else None


def _report_unknown_key(
    checker: _Checker,
    line: int | None,
    key: str,
    allowed: tuple[str, ...],
    where: str | None = None,
) -> bool:
    """Report an unknown overlay key; return True when a near-miss makes it an error."""
    prefix = f"{where}: " if where else ""
    listed = ", ".join(allowed)
    suggestion = _near_miss(key, allowed)
    if suggestion is not None:
        checker.add(
            line, f"{prefix}unknown key `{key}`; did you mean `{suggestion}`? Allowed: {listed}"
        )
        return True
    checker.warn(line, f"{prefix}unknown key `{key}` (ignored; allowed: {listed})")
    return False


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _texts(value: object, *, non_empty: bool) -> bool:
    return (
        isinstance(value, list)
        and (bool(value) or not non_empty)
        and all(_text(item) for item in value)
    )


_KINDS: dict[str, tuple[Callable[[object], bool], str]] = {
    "text": (_text, "a non-empty string"),
    "globs": (lambda v: _texts(v, non_empty=True), "a non-empty list of glob strings"),
    "ids": (lambda v: _texts(v, non_empty=False), "a list of why note ids"),
}


def _fields(
    entry: object,
    where: str,
    line: int | None,
    required: dict[str, str],
    optional: dict[str, str],
    checker: _Checker,
    *,
    warn_unknown: bool = False,
) -> dict[str, object] | None:
    """The entry's fields when every one is valid, else None after reporting each problem."""
    if not isinstance(entry, Mapping):
        checker.add(line, f"{where} must be a mapping of `key: value` lines")
        return None
    ok = True
    allowed = (*required, *optional)
    for key in entry:
        if key not in required and key not in optional:
            if warn_unknown:
                if _report_unknown_key(checker, entry.lines[key], key, allowed, where):
                    ok = False
            else:
                checker.add(
                    entry.lines[key], f"{where}: unknown key `{key}`; allowed: {', '.join(allowed)}"
                )
                ok = False
    for key, kind in (*required.items(), *optional.items()):
        if key not in entry:
            if key in required:
                checker.add(entry.line, f"{where}: `{key}` is required")
                ok = False
            continue
        test, description = _KINDS[kind]
        if not test(entry[key]):
            checker.add(entry.lines[key], f"{where}: `{key}` must be {description}")
            ok = False
    return dict(entry) if ok else None


def _relative_file(value: str) -> str | None:
    """`value` as a normalised repo-relative path, or None when it leaves the repo."""
    if value.startswith("/"):
        return None
    normal = posixpath.normpath(value)
    if normal == "." or normal == ".." or normal.startswith("../"):
        return None
    return normal


_DRIVE = re.compile(r"^[A-Za-z]:")


def _bad_pattern(pattern: str) -> bool:
    """Whether a path glob cannot name a repo-relative path as `glob_match` reads it."""
    return (
        pattern != pattern.strip()
        or pattern.startswith("/")
        or "\\" in pattern
        or bool(_DRIVE.match(pattern))
        or ".." in pattern.split("/")
    )


def _keep_patterns(
    patterns: Iterable[object], checker: _Checker, line: int | None, label: str
) -> tuple[str, ...]:
    """The globs that stay inside the repo; each other one is reported and left out."""
    kept = []
    for pattern in map(str, patterns):
        if _bad_pattern(pattern):
            checker.add(
                line,
                f"{label}: `{pattern}` must be a glob relative to the repo root, with no "
                "leading `/`, drive letter, `\\`, `..` segment or surrounding spaces",
            )
        else:
            kept.append(pattern)
    return tuple(kept)


def _note_file_ok(root: Path, rel: str, stem: str, checker: _Checker) -> bool:
    """Whether a note file stays inside the repo and has a valid id, else a problem."""
    if not inside_repo(root, rel):
        checker.add(None, "the note must be a file inside the repo, not a link out of it")
        return False
    if not ID.fullmatch(stem):
        checker.add(
            None,
            f"the id `{stem}` must be lowercase letters, digits and hyphens, "
            "starting with a letter or digit",
        )
        return False
    return True


def _note_files(root: Path, loaded: Loaded) -> list[Path]:
    """The `.md` files in the why directory, or none, reporting a path that is not a directory."""
    if present_but_not(root, WHY_DIR, "dir"):
        _Checker("why", WHY_DIR, loaded.problems).add(
            None, "the path must be a directory of notes, not a file"
        )
        return []
    directory = root / WHY_DIR
    return sorted(directory.glob("*.md")) if directory.is_dir() else []


def _load_notes(root: Path, loaded: Loaded) -> set[str]:
    """Load every valid note into `loaded.notes`; return every id a note file claims."""
    files = _note_files(root, loaded)
    ids = {file.stem for file in files}
    supersedes: list[tuple[_Checker, int | None, str]] = []
    for file in files:
        rel = f"{WHY_DIR}/{file.name}"
        checker = _Checker("why", rel, loaded.problems)
        if not _note_file_ok(root, rel, file.stem, checker):
            continue
        try:
            front, body, body_line = split_front_matter(file.read_text(encoding="utf-8"))
        except YamlError as exc:
            checker.add(exc.line, exc.message)
            continue
        except (OSError, UnicodeDecodeError) as exc:
            checker.add(None, f"cannot read the note: {exc}")
            continue
        fields = _fields(
            front,
            "front matter",
            1,
            {
                "title": "text",
                "status": "text",
                "decided": "text",
                "paths": "globs",
                "reopen-when": "text",
            },
            {"superseded-by": "text"},
            checker,
        )
        valid = fields is not None
        status = front.get("status")
        if _text(status) and status not in STATUSES:
            checker.add(front.lines["status"], "`status` must be accepted or superseded")
            valid = False
        decided = front.get("decided")
        if "decided" in front and not _valid_date(decided):
            if _text(decided):
                checker.add(front.lines["decided"], "`decided` must be a date, YYYY-MM-DD")
            valid = False
        superseded_by = front.get("superseded-by")
        if status == "superseded" and "superseded-by" not in front:
            checker.add(front.line, "a superseded note needs `superseded-by: <id>`")
            valid = False
        if _text(superseded_by):
            supersedes.append((checker, front.lines["superseded-by"], superseded_by))
        if not body.strip():
            checker.add(body_line, "the body is empty: say what was decided and why")
            valid = False
        if valid and fields is not None:
            loaded.notes[file.stem] = Note(
                id=file.stem,
                file=rel,
                title=str(fields["title"]),
                status=str(fields["status"]),
                paths=_keep_patterns(
                    fields["paths"],  # type: ignore[arg-type]
                    checker,
                    front.lines["paths"],
                    "paths",
                ),
                reopen_when=str(fields["reopen-when"]),
            )
    for checker, line, target in supersedes:
        if target not in ids:
            checker.add(line, f"`superseded-by: {target}` names no note in {WHY_DIR}/", "links")
    return ids


def _valid_date(value: object) -> bool:
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _entries(
    data: Mapping,
    key: str,
    required: dict[str, str],
    optional: dict[str, str],
    checker: _Checker,
    *,
    parent: str | None = None,
) -> Iterator[tuple[Mapping, dict[str, object]]]:
    """Each valid entry of the list under `key`, with its fields."""
    if key not in data:
        return
    value = data[key]
    if not isinstance(value, Sequence):
        prefix = f"{parent}: " if parent else ""
        checker.add(data.lines[key], f"{prefix}`{key}` must be a list")
        return
    label = f"{parent}.{key}" if parent else key
    for index, entry in enumerate(value):
        fields = _fields(
            entry,
            f"{label}[{index}]",
            value.lines[index],
            required,
            optional,
            checker,
            warn_unknown=True,
        )
        if fields is not None:
            yield entry, fields


class _OverlayLoader:
    def __init__(self, root: Path, loaded: Loaded, ids: set[str]) -> None:
        self.root = root
        self.loaded = loaded
        self.ids = ids
        self.checker = _Checker("overlay", OVERLAY_PATH, loaded.problems, loaded.warnings)

    def why_resolves(self, id_: str, line: int | None) -> bool:
        if id_ in self.ids:
            return True
        self.checker.add(line, f"why `{id_}` names no note in {WHY_DIR}/", "links")
        return False

    def read(self) -> Mapping | None:
        before = len(self.loaded.problems)
        try:
            data = parse_yaml((self.root / OVERLAY_PATH).read_text(encoding="utf-8"))
        except YamlError as exc:
            self.checker.add(exc.line, exc.message)
            self.loaded.review_problems.extend(self.loaded.problems[before:])
            self.loaded.evidence_problems.extend(self.loaded.problems[before:])
            return None
        except (OSError, UnicodeDecodeError) as exc:
            self.checker.add(None, f"cannot read the overlay: {exc}")
            self.loaded.review_problems.extend(self.loaded.problems[before:])
            self.loaded.evidence_problems.extend(self.loaded.problems[before:])
            return None
        if not isinstance(data, Mapping):
            line = data.line if isinstance(data, Sequence) else None
            self.checker.add(line, "the overlay must be a mapping with `version: 1`")
            self.loaded.review_problems.extend(self.loaded.problems[before:])
            self.loaded.evidence_problems.extend(self.loaded.problems[before:])
            return None
        allowed = (
            "version",
            "domains",
            "protected",
            "preflight",
            "pr_sections",
            "system_diff",
            "auto_merge",
            "hooks",
            "generated",
            "review",
            "evidence",
        )
        for key in data:
            if key not in allowed:
                before_key = len(self.loaded.problems)
                is_near = _report_unknown_key(self.checker, data.lines[key], key, allowed)
                if is_near:
                    near = _near_miss(key, allowed)
                    if near == "review":
                        self.loaded.review_problems.extend(self.loaded.problems[before_key:])
                    elif near == "evidence":
                        self.loaded.evidence_problems.extend(self.loaded.problems[before_key:])
        if "version" not in data:
            self.checker.add(data.line, "`version: 1` is required")
        elif not is_version_1(data["version"]):
            self.checker.add(data.lines["version"], "`version` must be 1")
        return data

    def brief(self, entry: Mapping, value: object) -> str | None:
        brief = _relative_file(str(value))
        if brief is not None and not inside_repo(self.root, brief):
            brief = None
        if brief is None:
            self.checker.add(entry.lines["brief"], "`brief` must be a path inside the repo")
        elif not (self.root / brief).is_file():
            self.checker.add(entry.lines["brief"], f"brief `{brief}` does not exist", "links")
            brief = None
        return brief

    def domains(self, data: Mapping) -> None:
        names: set[str] = set()
        required = {"name": "text", "paths": "globs"}
        optional = {"brief": "text", "why": "ids"}
        for entry, fields in _entries(data, "domains", required, optional, self.checker):
            name = str(fields["name"])
            if "brief" not in fields and not fields.get("why"):
                self.checker.add(entry.line, f"domain `{name}` needs a brief or why, or both")
                continue
            if name in names:
                self.checker.add(entry.lines["name"], f"duplicate domain name `{name}`")
                continue
            names.add(name)
            brief = self.brief(entry, fields["brief"]) if "brief" in fields else None
            why_line = entry.lines.get("why")
            why = tuple(
                str(id_) for id_ in fields.get("why") or () if self.why_resolves(id_, why_line)
            )
            paths = _keep_patterns(
                fields["paths"],  # type: ignore[arg-type]
                self.checker,
                entry.lines["paths"],
                f"domain `{name}` paths",
            )
            self.loaded.domains.append(Domain(name, paths, brief, why))

    def _path_entries(
        self, data: Mapping, key: str, *, parent: str | None = None
    ) -> list[Protected]:
        result: list[Protected] = []
        entries = _entries(
            data, key, {"path": "text"}, {"why": "text"}, self.checker, parent=parent
        )
        label = f"{parent}.{key}" if parent else key
        for entry, fields in entries:
            if not _keep_patterns([fields["path"]], self.checker, entry.lines["path"], label):
                continue
            why_id = fields.get("why")
            if why_id is not None and not self.why_resolves(str(why_id), entry.lines["why"]):
                why_id = None
            result.append(
                Protected(str(fields["path"]), str(why_id) if why_id is not None else None)
            )
        return result

    def protected(self, data: Mapping) -> None:
        self.loaded.protected.extend(self._path_entries(data, "protected"))

    def fixed_lists(self, data: Mapping) -> None:
        required = {"name": "text", "run": "text"}
        for _entry, fields in _entries(data, "preflight", required, {}, self.checker):
            self.loaded.preflight.append({"name": str(fields["name"]), "run": str(fields["run"])})
        entries = _entries(
            data, "pr_sections", {"heading": "text"}, {"guidance": "text"}, self.checker
        )
        for _entry, fields in entries:
            guidance = fields.get("guidance")
            self.loaded.pr_sections.append(
                {"heading": str(fields["heading"]), "guidance": guidance}  # type: ignore[dict-item]
            )

    def system_diff(self, data: Mapping) -> None:
        if "system_diff" not in data:
            return
        value = data["system_diff"]
        allowed = ", ".join(SYSTEM_DIFF_KEYS)
        if not isinstance(value, Mapping):
            self.checker.add(
                data.lines["system_diff"], f"`system_diff` must be a mapping of: {allowed}"
            )
            return
        for key in value:
            if key not in SYSTEM_DIFF_KEYS:
                _report_unknown_key(
                    self.checker, value.lines[key], key, SYSTEM_DIFF_KEYS, "system_diff"
                )
            elif not _texts(value[key], non_empty=False):
                self.checker.add(
                    value.lines[key], f"system_diff: `{key}` must be a list of glob strings"
                )
            else:
                self.loaded.system_diff[key] = _keep_patterns(
                    value[key], self.checker, value.lines[key], f"system_diff.{key}"
                )

    def _positive_int(self, key: str, raw: object, line: int | None, default: int) -> int:
        if type(raw) is int and raw > 0:
            return raw
        self.checker.add(line, f"auto_merge: `{key}` must be a positive integer")
        return default

    def _ceiling(self, raw: object, line: int | None) -> str:
        if isinstance(raw, str) and raw.strip().lower() in AUTO_MERGE_CEILINGS:
            return raw.strip().lower()
        self.checker.add(line, "auto_merge: `ceiling` must be `composes` or `extends`")
        return DEFAULT_AUTO_MERGE_CEILING

    def _criteria_check(self, raw: object, line: int | None) -> str:
        if isinstance(raw, str) and raw.strip().lower() in AUTO_MERGE_CRITERIA_CHECKS:
            return raw.strip().lower()
        self.checker.add(line, "auto_merge: `criteria_check` must be `required` or `off`")
        return DEFAULT_AUTO_MERGE_CRITERIA_CHECK

    def _blocked_types(self, raw: object, line: int | None) -> tuple[str, ...]:
        if isinstance(raw, Sequence) and all(
            isinstance(item, str) and _COMMIT_TYPE.fullmatch(item) for item in raw
        ):
            return tuple(dict.fromkeys(item.lower() for item in raw))
        self.checker.add(
            line, "auto_merge: `blocked_types` must be a list of Conventional Commit types"
        )
        return DEFAULT_AUTO_MERGE_BLOCKED_TYPES

    def _flag(self, key: str, raw: object, line: int | None, default: bool) -> bool:
        if type(raw) is bool:
            return raw
        self.checker.add(line, f"auto_merge: `{key}` must be true or false")
        return default

    def _test_files(self, raw: object, line: int | None) -> tuple[str, ...]:
        if isinstance(raw, Sequence) and _texts(raw, non_empty=False):
            return _keep_patterns(raw, self.checker, line, "auto_merge.test_files")
        self.checker.add(line, "auto_merge: `test_files` must be a list of glob strings")
        return ()

    def auto_merge(self, data: Mapping) -> None:
        if "auto_merge" not in data:
            return
        value = data["auto_merge"]
        allowed = ", ".join(AUTO_MERGE_KEYS)
        if not isinstance(value, Mapping):
            self.checker.add(
                data.lines["auto_merge"], f"`auto_merge` must be a mapping of: {allowed}"
            )
            self.loaded.auto_merge = AutoMerge(declared=True)
            return
        ceiling = DEFAULT_AUTO_MERGE_CEILING
        max_files = DEFAULT_AUTO_MERGE_MAX_FILES
        max_lines = DEFAULT_AUTO_MERGE_MAX_LINES
        blocked_types = DEFAULT_AUTO_MERGE_BLOCKED_TYPES
        never: list[Protected] = []
        watch: str | None = None
        criteria_check = DEFAULT_AUTO_MERGE_CRITERIA_CHECK
        block_breaking = DEFAULT_AUTO_MERGE_BLOCK_BREAKING
        block_binary = DEFAULT_AUTO_MERGE_BLOCK_BINARY
        test_files: tuple[str, ...] = ()
        for key in value:
            if key not in AUTO_MERGE_KEYS:
                _report_unknown_key(
                    self.checker, value.lines[key], key, AUTO_MERGE_KEYS, "auto_merge"
                )
                continue
            raw, line = value[key], value.lines[key]
            if key == "ceiling":
                ceiling = self._ceiling(raw, line)
            elif key == "max_files":
                max_files = self._positive_int(key, raw, line, DEFAULT_AUTO_MERGE_MAX_FILES)
            elif key == "max_lines":
                max_lines = self._positive_int(key, raw, line, DEFAULT_AUTO_MERGE_MAX_LINES)
            elif key == "blocked_types":
                blocked_types = self._blocked_types(raw, line)
            elif key == "never":
                never = self._path_entries(value, "never", parent="auto_merge")
            elif key == "watch":
                if _text(raw):
                    watch = str(raw)
                else:
                    self.checker.add(line, "auto_merge: `watch` must be a non-empty string")
            elif key == "criteria_check":
                criteria_check = self._criteria_check(raw, line)
            elif key == "block_breaking":
                block_breaking = self._flag(key, raw, line, DEFAULT_AUTO_MERGE_BLOCK_BREAKING)
            elif key == "block_binary":
                block_binary = self._flag(key, raw, line, DEFAULT_AUTO_MERGE_BLOCK_BINARY)
            elif key == "test_files":
                test_files = self._test_files(raw, line)
        self.loaded.auto_merge = AutoMerge(
            declared=True,
            ceiling=ceiling,
            max_files=max_files,
            max_lines=max_lines,
            blocked_types=blocked_types,
            never=tuple(never),
            watch=watch,
            criteria_check=criteria_check,
            block_breaking=block_breaking,
            block_binary=block_binary,
            test_files=test_files,
        )

    def hooks(self, data: Mapping) -> None:
        if "hooks" not in data:
            return
        value = data["hooks"]
        if not isinstance(value, Mapping):
            self.checker.add(
                data.lines["hooks"], f"`hooks` must be a mapping of: {', '.join(HOOKS_KEYS)}"
            )
            return
        flags: dict[str, bool] = {}
        for key in value:
            if key not in HOOKS_KEYS:
                _report_unknown_key(self.checker, value.lines[key], key, HOOKS_KEYS, "hooks")
            elif type(value[key]) is bool:
                flags[key] = value[key]
            else:
                self.checker.add(value.lines[key], f"hooks: `{key}` must be true or false")
        self.loaded.hooks = Hooks(**flags)

    def generated(self, data: Mapping) -> None:
        entries = _entries(
            data, "generated", {"path": "text"}, {"regenerate": "text"}, self.checker
        )
        for entry, fields in entries:
            index = next(i for i, item in enumerate(data["generated"]) if item is entry)
            label = f"generated[{index}].path"
            if not _keep_patterns([fields["path"]], self.checker, entry.lines["path"], label):
                continue
            regenerate = fields.get("regenerate")
            self.loaded.generated.append(
                Generated(str(fields["path"]), str(regenerate) if regenerate is not None else None)
            )

    def review(self, data: Mapping) -> None:
        if "review" not in data:
            return
        before = len(self.loaded.problems)
        value = data["review"]
        if not isinstance(value, Mapping):
            self.checker.add(
                data.lines["review"], f"`review` must be a mapping of: {', '.join(REVIEW_KEYS)}"
            )
            self.loaded.review = Review(declared=True)
            self.loaded.review_problems.extend(self.loaded.problems[before:])
            return
        for key in value:
            if key not in REVIEW_KEYS:
                _report_unknown_key(self.checker, value.lines[key], key, REVIEW_KEYS, "review")
        seen: set[str] = set()
        reviewers: list[Reviewer] = []
        entries = _entries(
            value, "reviewers", {"login": "text"}, {"check": "text"}, self.checker, parent="review"
        )
        for entry, fields in entries:
            index = next(i for i, item in enumerate(value["reviewers"]) if item is entry)
            label = f"review.reviewers[{index}]"
            login = str(fields["login"])
            if login != login.strip():
                self.checker.add(
                    entry.lines["login"], f"{label}: `login` must not have surrounding spaces"
                )
                continue
            check = str(fields["check"]) if "check" in fields else None
            if check is not None and check != check.strip():
                self.checker.add(
                    entry.lines["check"], f"{label}: `check` must not have surrounding spaces"
                )
                continue
            lowered = login.lower()
            if lowered in seen:
                self.checker.add(
                    entry.lines["login"], f"{label}: duplicate reviewer login `{login}`"
                )
                continue
            seen.add(lowered)
            reviewers.append(Reviewer(login=login, check=check))
        self.loaded.review = Review(declared="reviewers" in value, reviewers=tuple(reviewers))
        self.loaded.review_problems.extend(self.loaded.problems[before:])

    def _strict_keys(self, mapping: Mapping, allowed: tuple[str, ...], where: str) -> None:
        listed = ", ".join(allowed)
        for key in mapping:
            if key not in allowed:
                suggestion = _near_miss(key, allowed)
                hint = f"; did you mean `{suggestion}`?" if suggestion is not None else ""
                self.checker.add(
                    mapping.lines[key],
                    f"{where}: unknown key `{key}`{hint} Allowed: {listed}",
                )

    def _evidence_verification(self, raw: object, line: int | None) -> EvidenceVerification:
        if not isinstance(raw, Mapping):
            self.checker.add(
                line,
                f"`evidence.verification` must be a mapping of: {', '.join(EVIDENCE_VERIFICATION_KEYS)}",
            )
            return EvidenceVerification()
        self._strict_keys(raw, EVIDENCE_VERIFICATION_KEYS, "evidence.verification")
        heading = DEFAULT_EVIDENCE_HEADING
        if "heading" in raw:
            val = raw["heading"]
            if not _text(val):
                self.checker.add(
                    raw.lines["heading"],
                    "evidence.verification: `heading` must be a non-empty string",
                )
            else:
                heading = str(val).strip()
        command: str | None = None
        if "command" in raw:
            val = raw["command"]
            if not _text(val):
                self.checker.add(
                    raw.lines["command"],
                    "evidence.verification: `command` must be a non-empty string",
                )
            else:
                command = str(val).strip()
        phases: list[EvidencePhase] = []
        if "phases" in raw:
            seq = raw["phases"]
            if not isinstance(seq, Sequence) or not seq:
                self.checker.add(
                    raw.lines["phases"],
                    "evidence.verification: `phases` must be a non-empty list of phase mappings",
                )
            else:
                phases = self._evidence_phases(seq)
        if "command" in raw and "phases" in raw:
            self.checker.add(
                line,
                "evidence.verification: set either `command` or `phases`, not both",
            )
        return EvidenceVerification(heading=heading, command=command, phases=tuple(phases))

    def _evidence_phases(self, seq: Sequence) -> list[EvidencePhase]:
        names = [
            str(item["name"]).lower()
            if isinstance(item, Mapping) and _text(item.get("name"))
            else None
            for item in seq
        ]
        # Earlier phases by lowered name: (name, `blocks`), blocks None when invalid.
        earlier: dict[str, tuple[str, str | None]] = {}
        phases: list[EvidencePhase] = []
        for index, item in enumerate(seq):
            label = f"evidence.verification.phases[{index}]"
            if not isinstance(item, Mapping):
                self.checker.add(seq.lines[index], f"{label} must be a mapping")
                continue
            later = {name for name in names[index + 1 :] if name is not None}
            phase = self._evidence_phase(item, label, seq.lines[index], earlier, later)
            if phase is None:
                own = names[index]
                if own is not None:
                    earlier.setdefault(own, (str(item["name"]), None))
                continue
            lowered = phase.name.lower()
            if any(kept.name.lower() == lowered for kept in phases):
                self.checker.add(
                    item.lines["name"], f"{label}: duplicate phase name `{phase.name}`"
                )
                continue
            earlier[lowered] = (phase.name, phase.blocks)
            phases.append(phase)
        return phases

    def _evidence_phase(
        self,
        item: Mapping,
        label: str,
        line: int | None,
        earlier: dict[str, tuple[str, str | None]],
        later: set[str],
    ) -> EvidencePhase | None:
        self._strict_keys(item, EVIDENCE_PHASE_KEYS, label)
        p_name = item.get("name")
        p_cmd = item.get("command")
        ok = True
        if not _text(p_name) or any(ch.isspace() for ch in str(p_name)):
            self.checker.add(
                item.lines.get("name", line),
                f"{label}: `name` must be a non-empty string with no whitespace",
            )
            ok = False
        if not _text(p_cmd):
            self.checker.add(
                item.lines.get("command", line),
                f"{label}: `command` must be a non-empty string",
            )
            ok = False
        blocks = self._evidence_blocks(item, label)
        own = str(p_name).lower() if _text(p_name) else None
        after = self._evidence_after(item, label, blocks, "phase", earlier, later=later, own=own)
        if not ok or blocks is None or after is False:
            return None
        return EvidencePhase(
            name=str(p_name),
            command=str(p_cmd).strip(),
            blocks=blocks,
            after=after if isinstance(after, str) else None,
        )

    def _evidence_blocks(self, item: Mapping, label: str) -> str | None:
        """The step's `blocks` gate, the default when unset, or None when invalid."""
        if "blocks" not in item:
            return DEFAULT_EVIDENCE_GATE
        val = item["blocks"]
        if not isinstance(val, str) or val not in EVIDENCE_GATES:
            self.checker.add(
                item.lines["blocks"],
                f"{label}: `blocks` must be one of: {', '.join(EVIDENCE_GATES)}",
            )
            return None
        return val

    def _evidence_after(
        self,
        item: Mapping,
        label: str,
        blocks: str | None,
        step: str,
        earlier: dict[str, tuple[str, str | None]],
        *,
        later: set[str],
        own: str | None = None,
    ) -> str | None | bool:
        """The declared name of the phase `after` names, None when unset, or False when invalid.

        `earlier` maps each phase the step may wait on (lowered name) to its
        declared name and `blocks`, None for a phase that was itself invalid.
        """
        if "after" not in item:
            return None
        at = item.lines["after"]
        val = item["after"]
        if not _text(val) or any(ch.isspace() for ch in str(val)):
            self.checker.add(at, f"{label}: `after` must be a phase name")
            return False
        name = str(val)
        lowered = name.lower()
        if own is not None and lowered == own:
            self.checker.add(at, f"{label}: `after` cannot name the phase itself")
            return False
        if lowered in later:
            self.checker.add(
                at,
                f"{label}: `after` names `{name}`, declared later; it must name an earlier phase",
            )
            return False
        if lowered not in earlier:
            self.checker.add(at, f"{label}: `after` names unknown phase `{name}`")
            return False
        declared, target_blocks = earlier[lowered]
        if blocks == "publish" and target_blocks == "merge":
            self.checker.add(
                at,
                f"{label}: a `blocks: publish` {step} cannot wait on `{name}`, which blocks merge",
            )
            return False
        return declared

    def _evidence_tracks(self, raw: Mapping) -> tuple[str, ...] | None:
        if "tracks" not in raw:
            return DEFAULT_EVIDENCE_REVIEW_TRACKS
        seq = raw["tracks"]
        if not isinstance(seq, Sequence) or not seq:
            self.checker.add(
                raw.lines["tracks"],
                f"evidence.review: `tracks` must be a non-empty list of: {', '.join(EVIDENCE_TRACKS)}",
            )
            return None
        tracks: list[str] = []
        ok = True
        for index, item in enumerate(seq):
            label = f"evidence.review.tracks[{index}]"
            if not isinstance(item, str) or item not in EVIDENCE_TRACKS:
                self.checker.add(
                    seq.lines[index],
                    f"{label}: unknown track `{item}`; use micro, direct or design",
                )
                ok = False
            elif item in tracks:
                self.checker.add(seq.lines[index], f"{label}: duplicate track `{item}`")
                ok = False
            else:
                tracks.append(item)
        return tuple(tracks) if ok else None

    def _evidence_review(
        self, raw: object, line: int | None, verification: EvidenceVerification | None = None
    ) -> EvidenceReview:
        if not isinstance(raw, Mapping):
            self.checker.add(
                line,
                f"`evidence.review` must be a mapping of: {', '.join(EVIDENCE_REVIEW_KEYS)}",
            )
            return EvidenceReview()
        self._strict_keys(raw, EVIDENCE_REVIEW_KEYS, "evidence.review")
        heading = DEFAULT_EVIDENCE_HEADING
        if "heading" in raw:
            val = raw["heading"]
            if not _text(val):
                self.checker.add(
                    raw.lines["heading"],
                    "evidence.review: `heading` must be a non-empty string",
                )
            else:
                heading = str(val).strip()
        block_label: str | None = None
        if "block_label" in raw:
            val = raw["block_label"]
            if not _text(val) or str(val) != str(val).strip():
                self.checker.add(
                    raw.lines["block_label"],
                    "evidence.review: `block_label` must be a non-empty string with no surrounding spaces",
                )
            else:
                block_label = str(val)
        skip_authors: list[str] = []
        if "skip_authors" in raw:
            seq = raw["skip_authors"]
            if not isinstance(seq, Sequence):
                self.checker.add(
                    raw.lines["skip_authors"],
                    "evidence.review: `skip_authors` must be a list of GitHub logins",
                )
            else:
                seen_logins: set[str] = set()
                for index, item in enumerate(seq):
                    if not _text(item) or str(item) != str(item).strip():
                        self.checker.add(
                            seq.lines[index],
                            f"evidence.review.skip_authors[{index}]: login must be a non-empty string with no surrounding spaces",
                        )
                        continue
                    login = str(item)
                    lowered = login.lower()
                    if lowered not in seen_logins:
                        seen_logins.add(lowered)
                        skip_authors.append(login)
        blocks = self._evidence_blocks(raw, "evidence.review")
        after: str | None | bool = None
        phases = verification.phases if verification is not None else ()
        if "after" in raw and not phases:
            self.checker.add(
                raw.lines["after"],
                "evidence.review: `after` needs `evidence.verification.phases`; "
                "there is no phase to wait on",
            )
        else:
            after = self._evidence_after(
                raw,
                "evidence.review",
                blocks,
                "review",
                {phase.name.lower(): (phase.name, phase.blocks) for phase in phases},
                later=set(),
            )
        tracks = self._evidence_tracks(raw)
        return EvidenceReview(
            heading=heading,
            block_label=block_label,
            skip_authors=tuple(skip_authors),
            blocks=blocks or DEFAULT_EVIDENCE_GATE,
            after=after if isinstance(after, str) else None,
            tracks=tracks or DEFAULT_EVIDENCE_REVIEW_TRACKS,
        )

    def evidence(self, data: Mapping) -> None:
        if "evidence" not in data:
            return
        before = len(self.loaded.problems)
        value = data["evidence"]
        if not isinstance(value, Mapping):
            self.checker.add(
                data.lines["evidence"],
                f"`evidence` must be a mapping of: {', '.join(EVIDENCE_KEYS)}",
            )
            self.loaded.evidence = EvidenceConfig(declared=True)
            self.loaded.evidence_problems.extend(self.loaded.problems[before:])
            return
        self._strict_keys(value, EVIDENCE_KEYS, "evidence")
        verification = (
            self._evidence_verification(value["verification"], value.lines["verification"])
            if "verification" in value
            else EvidenceVerification()
        )
        review = (
            self._evidence_review(value["review"], value.lines["review"], verification)
            if "review" in value
            else EvidenceReview()
        )
        self.loaded.evidence = EvidenceConfig(
            declared=True, verification=verification, review=review
        )
        self.loaded.evidence_problems.extend(self.loaded.problems[before:])


def _load_overlay(root: Path, loaded: Loaded, ids: set[str]) -> None:
    if present_but_not(root, OVERLAY_PATH, "file"):
        loaded.present = True
        before = len(loaded.problems)
        _Checker("overlay", OVERLAY_PATH, loaded.problems).add(
            None, "the overlay must be a file, not a directory or a broken link"
        )
        loaded.review_problems.extend(loaded.problems[before:])
        loaded.evidence_problems.extend(loaded.problems[before:])
        return
    if not (root / OVERLAY_PATH).is_file():
        return
    loaded.present = True
    loader = _OverlayLoader(root, loaded, ids)
    if not inside_repo(root, OVERLAY_PATH):
        before = len(loaded.problems)
        loader.checker.add(None, "the overlay must be a file inside the repo, not a link out of it")
        loaded.review_problems.extend(loaded.problems[before:])
        loaded.evidence_problems.extend(loaded.problems[before:])
        return
    data = loader.read()
    if data is None:
        return
    loader.domains(data)
    loader.protected(data)
    loader.fixed_lists(data)
    loader.system_diff(data)
    loader.auto_merge(data)
    loader.hooks(data)
    loader.generated(data)
    loader.review(data)
    loader.evidence(data)


def load(root: Path) -> Loaded:
    """The overlay and why notes under `root`, with every problem found.

    An invalid entry or note is reported and left out; the valid rest is
    kept, so a match still covers what it can.
    """
    loaded = Loaded()
    ids = _load_notes(root, loaded)
    _load_overlay(root, loaded, ids)
    return loaded


def parse_evidence(text: str, path: str = OVERLAY_PATH) -> tuple[EvidenceConfig, list[Problem]]:
    """Parse and validate only the `evidence` section from raw overlay YAML text."""
    loaded = Loaded(present=True)
    checker = _Checker("overlay", path, loaded.problems)
    try:
        data = parse_yaml(text)
    except YamlError as exc:
        checker.add(exc.line, exc.message)
        loaded.evidence_problems.extend(loaded.problems)
        return loaded.evidence, loaded.evidence_problems
    if not isinstance(data, Mapping):
        checker.add(None, "the overlay must be a YAML mapping")
        loaded.evidence_problems.extend(loaded.problems)
        return loaded.evidence, loaded.evidence_problems
    if "version" not in data or not is_version_1(data["version"]):
        checker.add(data.lines.get("version"), "overlay `version` must be 1")
        loaded.evidence_problems.extend(loaded.problems)
        return loaded.evidence, loaded.evidence_problems
    loader = _OverlayLoader(Path("."), loaded, set())
    loader.evidence(data)
    return loaded.evidence, loaded.evidence_problems


# --- overlay match ------------------------------------------------------------


def match(loaded: Loaded, paths: list[str]) -> dict[str, object]:
    briefs = []
    via: dict[str, list[str]] = {}
    matched_by_note: dict[str, set[str]] = {}

    def credit(note_id: str, reason: str, matched: list[str]) -> None:
        note = loaded.notes.get(note_id)
        if note is None or note.status != "accepted":
            return
        reasons = via.setdefault(note_id, [])
        if reason not in reasons:
            reasons.append(reason)
        matched_by_note.setdefault(note_id, set()).update(matched)

    for note in loaded.notes.values():
        matched = _matched(note.paths, paths)
        if matched:
            credit(note.id, "paths", matched)
    for domain in loaded.domains:
        matched = _matched(domain.paths, paths)
        if not matched:
            continue
        if domain.brief is not None:
            briefs.append({"domain": domain.name, "brief": domain.brief, "matched": matched})
        for note_id in domain.why:
            credit(note_id, f"domain:{domain.name}", matched)
    protected = []
    for entry in loaded.protected:
        matched = _matched((entry.path,), paths)
        if not matched:
            continue
        protected.append({"pattern": entry.path, "why": entry.why, "matched": matched})
        if entry.why is not None:
            credit(entry.why, "protected", matched)
    generated = []
    for gen in loaded.generated:
        matched = _matched((gen.path,), paths)
        if matched:
            generated.append(
                {"pattern": gen.path, "regenerate": gen.regenerate, "matched": matched}
            )
    why = [
        {
            "id": note_id,
            "file": loaded.notes[note_id].file,
            "title": loaded.notes[note_id].title,
            "reopenWhen": loaded.notes[note_id].reopen_when,
            "matched": sorted(matched_by_note[note_id]),
            "via": via[note_id],
        }
        for note_id in sorted(via)
    ]
    return {
        "overlay": {"present": loaded.present, "path": OVERLAY_PATH},
        "paths": paths,
        "briefs": briefs,
        "why": why,
        "protected": protected,
        "preflight": loaded.preflight,
        "prSections": loaded.pr_sections,
        "autoMerge": loaded.auto_merge.as_json(),
        "hooks": loaded.hooks.as_json(),
        "generated": generated,
        "review": loaded.review.as_json(),
        "evidence": loaded.evidence.as_json(),
        "errors": [problem.as_error() for problem in loaded.problems],
        "warnings": [warning.as_error() for warning in loaded.warnings],
    }


def _repo_path(root: Path, raw: str, command: str) -> str:
    hint = "pass paths relative to the repository root, as `git diff --name-only` prints them"
    if Path(raw).is_absolute():
        try:
            relative = Path(raw).resolve().relative_to(root.resolve())
        except ValueError:
            raise UsageError(f"{command}: {raw} is outside the repository", hint) from None
        normal = relative.as_posix()
    else:
        normal = _relative_file(raw.replace("\\", "/")) or ""
    if not normal or normal == ".":
        raise UsageError(f"{command}: {raw} is not a file path inside the repository", hint)
    return normal


def _git_paths(root: Path, *args: str) -> list[str]:
    result = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if result.returncode != 0:
        raise ToolError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return [path for path in result.stdout.split("\0") if path]


def diff_paths(root: Path, ref: str, *, committed: bool = False) -> list[str]:
    """Every path changed against `ref`: committed, staged, unstaged and untracked.

    With `committed`, only the paths `git diff <ref>...HEAD` names.
    """
    paths = _git_paths(
        root, "diff", "--name-only", "--no-renames", "--relative", "-z", f"{ref}...HEAD"
    )
    if committed:
        return paths
    return [
        *paths,
        *_git_paths(root, "diff", "--name-only", "--no-renames", "--relative", "-z", "HEAD"),
        *_git_paths(root, "ls-files", "--others", "--exclude-standard", "-z"),
    ]


MATCH_HELP = """\
Usage:
  sdlc-tools overlay match [--diff <ref>] [<path>...]

Read the repo's overlay (.ai/sdlc/overlay.yaml) and why notes
(.ai/sdlc/why/<id>.md), and list which apply to the given paths: the
domain briefs to read, the accepted why notes to respect, and the protected
paths touched. With no path and no --diff, `paths` is empty and nothing
matches. It also prints the overlay's preflight checks, pull request sections
and resolved auto-merge policy, which apply to every change. The repo is found
from the current directory as `sdlc-tools bindings` finds it.

Arguments:
  <path>        A repo-relative path, as `git diff --name-only` prints it.
  --diff <ref>  Add every path changed against <ref>: `git diff <ref>...HEAD`,
                staged and unstaged changes, and untracked files.
  Paths are deduplicated and sorted. Globs match from the repo root: `**`
  is any number of segments, `*` and `?` stay within one segment, and a
  pattern ending in / covers its whole directory.

Output:
  JSON on stdout:
    overlay     {present, path}: whether .ai/sdlc/overlay.yaml exists
    paths       the paths matched against
    briefs      [{domain, brief, matched}]: a matching domain's brief file
    why         [{id, file, title, reopenWhen, matched, via}]: each accepted
                note that applies, via its own `paths`, `domain:<name>` or
                `protected`. A superseded note never appears
    protected   [{pattern, why, matched}]: each protected pattern touched
    generated   [{pattern, regenerate, matched}]: each generated pattern
                touched. `regenerate` is the command, or null
    preflight   [{name, run}]: every preflight check, whatever the paths
    prSections  [{heading, guidance}]: every extra pull request section
    autoMerge   {declared, ceiling, maxFiles, maxLines, blockedTypes, never,
                watch, criteriaCheck, blockBreaking, blockBinary,
                testFiles}: the auto-merge policy resolved with defaults,
                and whether the overlay declared `auto_merge`
    hooks       {guard, context}: the hooks the overlay turns on, false
                when unset
    review      {declared, reviewers}: whether the overlay declared
                `review.reviewers`, and each reviewer `{login, check}` (check is
                null when unset)
    evidence    {declared, verification, review}: whether the overlay declared
                `evidence`, and its resolved verification and review config
    errors      [{path, line, message}]: every problem in the overlay or a
                note. Stop when non-empty and ask the human to run
                `sdlc-tools inspect`; the valid parts still match
    warnings    [{path, line, message}]: unknown keys in the overlay that this
                install ignores. Print them and continue

Exit codes:
  0  Printed, with or without errors or warnings in the overlay or notes.
  1  A git call for --diff failed, such as an unknown <ref>.
  2  Wrong call: a path outside the repo, or an unknown option.

Example:
  uv run --project "$T" sdlc-tools overlay match src/billing/invoice.py
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

_STRINGS = {"type": "array", "items": {"type": "string"}}
_PROBLEM = {
    "type": "object",
    "properties": {
        "path": {"type": "string"},
        "line": {"type": ["integer", "null"]},
        "message": {"type": "string"},
    },
    "required": ["path", "line", "message"],
    "additionalProperties": False,
}

AUTO_MERGE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "declared": {"type": "boolean"},
        "ceiling": {"enum": list(AUTO_MERGE_CEILINGS)},
        "maxFiles": {"type": "integer", "minimum": 1},
        "maxLines": {"type": "integer", "minimum": 1},
        "blockedTypes": _STRINGS,
        "never": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "why": {"type": ["string", "null"]},
                },
                "required": ["path", "why"],
                "additionalProperties": False,
            },
        },
        "watch": {"type": ["string", "null"]},
        "criteriaCheck": {"enum": list(AUTO_MERGE_CRITERIA_CHECKS)},
        "blockBreaking": {"type": "boolean"},
        "blockBinary": {"type": "boolean"},
        "testFiles": _STRINGS,
    },
    "required": [
        "declared",
        "ceiling",
        "maxFiles",
        "maxLines",
        "blockedTypes",
        "never",
        "watch",
        "criteriaCheck",
        "blockBreaking",
        "blockBinary",
        "testFiles",
    ],
    "additionalProperties": False,
}

MATCH_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "overlay": {
            "type": "object",
            "properties": {"present": {"type": "boolean"}, "path": {"type": "string"}},
            "required": ["present", "path"],
            "additionalProperties": False,
        },
        "paths": _STRINGS,
        "briefs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "domain": {"type": "string"},
                    "brief": {"type": "string"},
                    "matched": _STRINGS,
                },
                "required": ["domain", "brief", "matched"],
                "additionalProperties": False,
            },
        },
        "why": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "file": {"type": "string"},
                    "title": {"type": "string"},
                    "reopenWhen": {"type": "string"},
                    "matched": _STRINGS,
                    "via": {
                        "type": "array",
                        "items": {"type": "string", "pattern": "^(paths|protected|domain:.+)$"},
                    },
                },
                "required": ["id", "file", "title", "reopenWhen", "matched", "via"],
                "additionalProperties": False,
            },
        },
        "protected": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "why": {"type": ["string", "null"]},
                    "matched": _STRINGS,
                },
                "required": ["pattern", "why", "matched"],
                "additionalProperties": False,
            },
        },
        "preflight": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "run": {"type": "string"}},
                "required": ["name", "run"],
                "additionalProperties": False,
            },
        },
        "prSections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "guidance": {"type": ["string", "null"]},
                },
                "required": ["heading", "guidance"],
                "additionalProperties": False,
            },
        },
        "autoMerge": AUTO_MERGE_SCHEMA,
        "hooks": {
            "type": "object",
            "properties": {"guard": {"type": "boolean"}, "context": {"type": "boolean"}},
            "required": ["guard", "context"],
            "additionalProperties": False,
        },
        "generated": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "regenerate": {"type": ["string", "null"]},
                    "matched": _STRINGS,
                },
                "required": ["pattern", "regenerate", "matched"],
                "additionalProperties": False,
            },
        },
        "review": {
            "type": "object",
            "properties": {
                "declared": {"type": "boolean"},
                "reviewers": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "login": {"type": "string"},
                            "check": {"type": ["string", "null"]},
                        },
                        "required": ["login", "check"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["declared", "reviewers"],
            "additionalProperties": False,
        },
        "evidence": {
            "type": "object",
            "properties": {
                "declared": {"type": "boolean"},
                "verification": {
                    "type": "object",
                    "properties": {
                        "heading": {"type": "string"},
                        "command": {"type": ["string", "null"]},
                        "phases": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "command": {"type": "string"},
                                    "blocks": {"enum": list(EVIDENCE_GATES)},
                                    "after": {"type": ["string", "null"]},
                                },
                                "required": ["name", "command", "blocks", "after"],
                                "additionalProperties": False,
                            },
                        },
                    },
                    "required": ["heading", "command", "phases"],
                    "additionalProperties": False,
                },
                "review": {
                    "type": "object",
                    "properties": {
                        "heading": {"type": "string"},
                        "blockLabel": {"type": ["string", "null"]},
                        "skipAuthors": _STRINGS,
                        "blocks": {"enum": list(EVIDENCE_GATES)},
                        "after": {"type": ["string", "null"]},
                        "tracks": {
                            "type": "array",
                            "items": {"enum": list(EVIDENCE_TRACKS)},
                            "minItems": 1,
                            "uniqueItems": True,
                        },
                    },
                    "required": [
                        "heading",
                        "blockLabel",
                        "skipAuthors",
                        "blocks",
                        "after",
                        "tracks",
                    ],
                    "additionalProperties": False,
                },
            },
            "required": ["declared", "verification", "review"],
            "additionalProperties": False,
        },
        "errors": {"type": "array", "items": _PROBLEM},
        "warnings": {"type": "array", "items": _PROBLEM},
    },
    "required": [
        "overlay",
        "paths",
        "briefs",
        "why",
        "protected",
        "preflight",
        "prSections",
        "autoMerge",
        "hooks",
        "generated",
        "review",
        "evidence",
        "errors",
        "warnings",
    ],
    "additionalProperties": False,
}


def changed_paths(
    command: str, args: list[str], *, require_input: bool = True, committed_flag: bool = False
) -> tuple[Path, list[str]]:
    """The repo root and the sorted paths `[--diff <ref>] [<path>...]` names, for `command`.

    With `require_input` false, naming no path and no ref is fine: the paths are empty.
    With `committed_flag`, the command also takes `--committed`, which narrows
    `--diff` to the paths committed in `<ref>...HEAD`.
    """
    parsed = parse(
        command,
        args,
        optional=("path",),
        options=("--diff",),
        flags=("--committed",) if committed_flag else (),
        variadic=True,
    )
    ref = parsed.options.get("--diff")
    committed = "--committed" in parsed.flags
    if committed and ref is None:
        raise UsageError(
            f"{command}: --committed needs --diff <ref>",
            "pass the base branch, such as --diff origin/main --committed",
        )
    if require_input and not parsed.positionals and ref is None:
        raise UsageError(
            f"{command} needs a <path> or --diff <ref>",
            "pass the changed paths, or --diff <base branch> to read them from git",
        )
    if ref is not None and (not ref or ref.startswith("-")):
        raise UsageError(
            f"{command}: --diff takes a git ref, got `{ref}`",
            "pass the base branch, such as --diff origin/main",
        )
    root = repo_root(Path.cwd())
    paths = {_repo_path(root, raw, command) for raw in parsed.positionals}
    if ref is not None:
        paths.update(diff_paths(root, ref, committed=committed))
    return root, sorted(paths)


def run_match(args: list[str]) -> int:
    root, paths = changed_paths("overlay match", args, require_input=False)
    print(json.dumps(match(load(root), paths), indent=2, ensure_ascii=False))
    return 0
