"""`sdlc-tools bindings`: a bindings table of the repo, such as Dev flow bindings, as JSON."""

from __future__ import annotations

import json
import posixpath
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from .cliargs import parse
from .errors import ToolError, UsageError
from .sanitize import KINDS, clean

FILES = ("CLAUDE.md", "AGENTS.md")
AUTO_MERGE_ROW = "Auto-merge"
DEFAULT_SECTION = "Dev flow bindings"
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_SYMLINK_MODE = "120000"
_BLOB_MODES = ("100644", "100755")


def parse_auto_merge(value: str | None) -> Literal["off", "on"]:
    """Parse an `Auto-merge` cell: `off` or `on`, case-insensitive.

    Absent or blank means `off`. Optional surrounding single backticks are
    allowed. Raises ValueError on any other value.
    """
    if value is None or not value.strip():
        return "off"
    text = value.strip()
    if len(text) >= 2 and text[0] == "`" and text[-1] == "`":
        text = text[1:-1].strip()
    lowered = text.lower()
    if lowered == "on":
        return "on"
    if lowered == "off":
        return "off"
    raise ValueError(f"`{AUTO_MERGE_ROW}` row is {value.strip()!r}; expected `off` or `on`")


@dataclass(frozen=True)
class PolicyRow:
    """A Dev flow bindings row that sets how the PR lifecycle runs.

    `values` lists the allowed values; the first is the default.
    """

    key: str
    label: str
    values: tuple[str, ...]

    @property
    def default(self) -> str:
        return self.values[0]

    @property
    def allowed(self) -> str:
        return " or ".join(f"`{value}`" for value in self.values)


POLICY_ROWS = (
    PolicyRow("prStateOnOpen", "PR state on open", ("draft", "ready")),
    PolicyRow("inReviewMove", "In review move", ("agent", "workflow")),
    PolicyRow("orchestratorBranch", "Orchestrator branch", ("new", "keep")),
    PolicyRow("baseSync", "Base sync", ("first push", "every push")),
)


class PolicyValueError(ValueError):
    """A policy row whose value is outside its allowed set. `shown` is cleaned."""

    def __init__(self, row: PolicyRow, shown: str) -> None:
        super().__init__(f"`{row.label}` row is {shown!r}; expected {row.allowed}")
        self.row = row
        self.shown = shown


def parse_policy(row: PolicyRow, value: str | None) -> dict[str, str]:
    """Parse a policy row's cell into `{"value", "source"}`.

    Letter case, surrounding whitespace and one pair of surrounding backticks
    are ignored, and inner runs of whitespace read as one space. Absent,
    blank or `unknown` is the row's default, with source `default`. Raises
    PolicyValueError on any other value outside `row.values`.
    """
    if value is None or not value.strip():
        return {"value": row.default, "source": "default"}
    text = value.strip()
    if len(text) >= 2 and text[0] == "`" and text[-1] == "`":
        text = text[1:-1]
    normal = " ".join(text.split()).lower()
    if normal == "unknown":
        return {"value": row.default, "source": "default"}
    if normal in row.values:
        return {"value": normal, "source": "row"}
    raise PolicyValueError(row, clean(value.strip(), dict.fromkeys(KINDS, 0)))


@dataclass(frozen=True)
class Bindings:
    file: str | None
    rows: dict[str, str]
    section: str = DEFAULT_SECTION
    ref: str | None = None
    path: str | None = None

    @property
    def found(self) -> bool:
        return self.file is not None

    def value(self, label: str) -> str | None:
        return self.rows.get(label)

    def is_unknown(self, label: str) -> bool:
        value = self.rows.get(label)
        return value is not None and value.strip("` ").lower() == "unknown"

    def auto_merge(self) -> Literal["off", "on"]:
        return parse_auto_merge(self.value(AUTO_MERGE_ROW))

    @property
    def is_dev_flow(self) -> bool:
        return self.section.strip().lower() == DEFAULT_SECTION.lower()

    def policy(self) -> dict[str, dict[str, str]] | None:
        """Each policy row's value and source; None for a section other than Dev flow.

        Raises PolicyValueError for the first row outside its allowed set.
        """
        if not self.is_dev_flow:
            return None
        return {row.key: parse_policy(row, self.value(row.label)) for row in POLICY_ROWS}

    def as_json(self) -> dict[str, object]:
        return {
            "found": self.found,
            "file": self.file,
            "path": self.path,
            "section": self.section,
            "ref": self.ref,
            "rows": self.rows,
            "unknown": [label for label in self.rows if self.is_unknown(label)],
            "policy": self.policy(),
        }


def _cells(line: str) -> list[str]:
    """Split a table row on unescaped pipes, turning `\\|` back into `|`."""
    inner = line.strip()
    inner = inner.removeprefix("|")
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    parts = re.split(r"(?<!\\)\|", inner)
    return [part.strip().replace("\\|", "|") for part in parts]


def _is_separator(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{1,}:?", cell) for cell in cells if cell)


def _unfenced(lines: list[str]) -> Iterator[str | None]:
    """Each line, with None in place of a fence line or a line inside a fenced code block."""
    fence: str | None = None
    for line in lines:
        marker = _FENCE.match(line)
        if fence is not None:
            closes = marker is not None and not marker.group(2).strip()
            if closes and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence):
                fence = None
            yield None
        elif marker and not (marker.group(1)[0] == "`" and "`" in marker.group(2)):
            fence = marker.group(1)
            yield None
        else:
            yield line


def parse_section(text: str, section: str = DEFAULT_SECTION) -> dict[str, str] | None:
    """The first table under the first heading, of any level, whose text is `section`.

    The heading matches case-insensitively. None without such a heading.
    Headings and tables inside a ``` or ~~~ fenced code block are not read.
    """
    wanted = section.strip().lower()
    lines = text.replace("\r\n", "\n").split("\n")
    level = None
    rows: dict[str, str] = {}
    in_table = False
    header_seen = False
    for line in _unfenced(lines):
        if line is None:
            if in_table:
                break
            continue
        heading = _HEADING.match(line)
        if level is None:
            if heading and heading.group(2).strip().lower() == wanted:
                level = len(heading.group(1))
            continue
        if heading and len(heading.group(1)) <= level:
            break
        if line.lstrip().startswith("|"):
            in_table = True
            cells = _cells(line)
            if not header_seen:
                header_seen = True
                continue
            if _is_separator(cells) or len(cells) < 2 or not cells[0]:
                continue
            rows[cells[0]] = cells[1]
        elif in_table:
            break
    return None if level is None else rows


def read_bindings(repo: Path, section: str = DEFAULT_SECTION) -> Bindings:
    for name in FILES:
        path = repo / name
        if path.is_file():
            rows = parse_section(path.read_text(encoding="utf-8"), section)
            if rows is not None:
                return Bindings(file=name, rows=rows, section=section, path=name)
    return Bindings(file=None, rows={}, section=section)


def _git(cwd: Path, *args: str) -> str:
    """`git <args>` in `cwd`, its stdout as text. A failure raises ToolError, stderr cleaned."""
    try:
        result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)
    except OSError as exc:
        raise ToolError(f"git {args[0]} failed: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        detail = clean(detail, dict.fromkeys(KINDS, 0)) or f"exit {result.returncode}"
        raise ToolError(f"git {args[0]} failed: {detail}")
    return result.stdout.decode("utf-8", errors="replace")


def _tree_entry(root: Path, tree: str, path: str) -> tuple[str, str] | None:
    """The mode and object of `path` in `tree`, or None when the tree has no such entry."""
    out = _git(root, "ls-tree", "-z", tree, "--", path)
    for record in out.split("\0"):
        meta, _, name = record.partition("\t")
        if name == path:
            mode, _, rest = meta.partition(" ")
            return mode, rest.split(" ")[-1]
    return None


def _read_at(root: Path, tree: str, name: str) -> str | None:
    """`name` as it stands in `tree`, following one symlink; None when absent."""
    entry = _tree_entry(root, tree, name)
    if entry is not None and entry[0] == _SYMLINK_MODE:
        target = _git(root, "cat-file", "blob", entry[1])
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
        if posixpath.isabs(target) or resolved == ".." or resolved.startswith("../"):
            return None
        entry = _tree_entry(root, tree, resolved)
    if entry is None or entry[0] not in _BLOB_MODES:
        return None
    return _git(root, "cat-file", "blob", entry[1])


def read_bindings_at(start: Path, ref: str, section: str = DEFAULT_SECTION) -> Bindings:
    """The bindings at the top level of `start`'s repository as they stand at `ref`.

    CLAUDE.md, then AGENTS.md; a file absent at `ref`, or without the
    section, is passed over. Raises ToolError when git cannot resolve `ref`
    or `start` is outside a repository.
    """
    root = Path(_git(start, "rev-parse", "--show-toplevel").strip())
    try:
        tree = _git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{tree}}").strip()
    except ToolError as exc:
        shown = clean(ref, dict.fromkeys(KINDS, 0))
        raise ToolError(f"--ref {shown} is not a commit or tree git can resolve: {exc}") from exc
    for name in FILES:
        text = _read_at(root, tree, name)
        if text is not None:
            rows = parse_section(text, section)
            if rows is not None:
                return Bindings(file=name, rows=rows, section=section, ref=ref, path=name)
    return Bindings(file=None, rows={}, section=section, ref=ref)


def _top_level(directory: Path) -> Path | None:
    """The first directory at or above `directory` with `.git`; None outside a repository."""
    for candidate in (directory, *directory.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def repo_root(start: Path, section: str = DEFAULT_SECTION) -> Path:
    """The directory whose bindings apply to `start`.

    The nearest directory at or above `start` whose CLAUDE.md or AGENTS.md
    holds `section`, Dev flow bindings by default, searching no higher than
    the repository root, the first directory with `.git`. A nested AGENTS.md
    without the section is passed over. With no section anywhere, the
    repository root, or `start` outside a repository.
    """
    for candidate in (start, *start.parents):
        if read_bindings(candidate, section).found:
            return candidate
        if (candidate / ".git").exists():
            return candidate
    return start


def _new_section_file(directory: Path) -> str:
    """The file a new section goes in: CLAUDE.md, else an existing AGENTS.md."""
    if not (directory / "CLAUDE.md").is_file() and (directory / "AGENTS.md").is_file():
        return "AGENTS.md"
    return "CLAUDE.md"


HELP = """\
Usage:
  sdlc-tools bindings [--section <heading>] [--ref <git-ref>] [<repo>]

Read the first table under a bindings heading from CLAUDE.md, then AGENTS.md.
Without --ref: the nearest file at or above <repo> that holds the section,
searching no higher than the repository root. A nested AGENTS.md without it
is passed over. With --ref: the files at the repository's top level as they
stand at <git-ref>, with no nearest-directory search. A file that is a
symlink at the ref is read at its target, one level deep. A heading or
table inside a fenced code block is not read.

Arguments:
  <repo>  A path inside the repository. Default: the current directory.

Options:
  --section <heading>  The heading to read, matched case-insensitively at any
                       heading level. Default: `Dev flow bindings`.
  --ref <git-ref>      Read the files at this commit, branch or tag instead of
                       the working tree.

Output:
  JSON on stdout:
    found    true when the section exists
    file     CLAUDE.md or AGENTS.md, the file it came from; null if none
    path     the file to edit, from the repository's top level, such as
             apps/web/AGENTS.md. Outside a repository, an absolute path.
             With found false, the file a new section goes in, in <repo>
             itself: CLAUDE.md, or AGENTS.md when <repo> keeps one and no
             CLAUDE.md. With --ref, null when the section is not found
    section  the heading asked for, as given to --section
    ref      the --ref given; null when the working tree was read
    rows     every row, label to value, as written. An absent row is
             missing from this object
    unknown  the labels whose value is the literal `unknown`
    policy   the PR lifecycle rows of the Dev flow bindings, read as below;
             null when --section names another section. Every key is
             present, with found false too: {"value": <value>, "source":
             "row" | "default"}. A value is matched ignoring letter case,
             surrounding whitespace and one pair of surrounding backticks.
             An absent, blank or `unknown` row is its default, source
             `default`; any value outside the row's list exits 2.
               prStateOnOpen       `PR state on open`: draft (default), ready
               inReviewMove        `In review move`: agent (default),
                                   workflow
               orchestratorBranch  `Orchestrator branch`: new (default), keep
               baseSync            `Base sync`: first push (default),
                                   every push

Exit codes:
  0  Printed. A missing section is `found: false`, not an error.
  1  With --ref: git cannot resolve the ref, <repo> is outside a repository,
     or another git call failed. Without --ref this command makes no git call.
  2  Wrong call: an unknown option, an option without its value, or more than
     one <repo>. Also a policy row whose value is outside its list: nothing
     on stdout, an `error:` line naming the row, its file and the value, and
     a `hint:` line listing the allowed values.

Example:
  uv run --project "$T" sdlc-tools bindings .
  uv run --project "$T" sdlc-tools bindings --section "E2E bindings" .
  uv run --project "$T" sdlc-tools bindings --ref HEAD .
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "file": {"type": ["string", "null"], "enum": ["CLAUDE.md", "AGENTS.md", None]},
        "path": {"type": ["string", "null"]},
        "section": {"type": "string"},
        "ref": {"type": ["string", "null"]},
        "rows": {"type": "object", "additionalProperties": {"type": "string"}},
        "unknown": {"type": "array", "items": {"type": "string"}},
        "policy": {
            "oneOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "properties": {
                        row.key: {
                            "type": "object",
                            "properties": {
                                "value": {"enum": list(row.values)},
                                "source": {"enum": ["row", "default"]},
                            },
                            "required": ["value", "source"],
                            "additionalProperties": False,
                        }
                        for row in POLICY_ROWS
                    },
                    "required": [row.key for row in POLICY_ROWS],
                    "additionalProperties": False,
                },
            ]
        },
    },
    "required": ["found", "file", "path", "section", "ref", "rows", "unknown", "policy"],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    parsed = parse("bindings", args, optional=("repo",), options=("--section", "--ref"))
    start = Path(parsed.positionals[0]).resolve() if parsed.positionals else Path.cwd()
    section = parsed.options.get("--section", DEFAULT_SECTION)
    ref = parsed.options.get("--ref")
    if ref is None:
        root = repo_root(start, section)
        bindings = read_bindings(root, section)
        target = root / bindings.file if bindings.file else start / _new_section_file(start)
        top = _top_level(target.parent)
        path = target.relative_to(top).as_posix() if top else str(target)
        bindings = replace(bindings, path=path)
    else:
        bindings = read_bindings_at(start, ref, section)
    try:
        out = bindings.as_json()
    except PolicyValueError as exc:
        raise UsageError(
            f"bindings: `{exc.row.label}` row in {bindings.path or bindings.file} is {exc.shown!r}",
            f"set `{exc.row.label}` to {exc.row.allowed}, or leave it blank for "
            f"`{exc.row.default}`",
        ) from None
    print(json.dumps(out, indent=2))
    return 0
