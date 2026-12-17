"""`sdlc-tools bindings`: the repo's Dev flow bindings table as JSON."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .cliargs import parse

FILES = ("CLAUDE.md", "AGENTS.md")
AUTO_MERGE_ROW = "Auto-merge"
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_SECTION = "dev flow bindings"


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
class Bindings:
    file: str | None
    rows: dict[str, str]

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

    def as_json(self) -> dict[str, object]:
        return {
            "found": self.found,
            "file": self.file,
            "rows": self.rows,
            "unknown": [label for label in self.rows if self.is_unknown(label)],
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


def parse_section(text: str) -> dict[str, str] | None:
    """The first table under the `Dev flow bindings` heading, or None without the heading."""
    lines = text.replace("\r\n", "\n").split("\n")
    level = None
    rows: dict[str, str] = {}
    in_table = False
    header_seen = False
    for line in lines:
        heading = _HEADING.match(line)
        if level is None:
            if heading and heading.group(2).strip().lower() == _SECTION:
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


def read_bindings(repo: Path) -> Bindings:
    for name in FILES:
        path = repo / name
        if path.is_file():
            rows = parse_section(path.read_text(encoding="utf-8"))
            if rows is not None:
                return Bindings(file=name, rows=rows)
    return Bindings(file=None, rows={})


def repo_root(start: Path) -> Path:
    """The directory whose bindings apply to `start`.

    The nearest directory at or above `start` whose CLAUDE.md or AGENTS.md
    holds a Dev flow bindings section, searching no higher than the
    repository root, the first directory with `.git`. A nested AGENTS.md
    without the section is passed over. With no section anywhere, the
    repository root, or `start` outside a repository.
    """
    for candidate in (start, *start.parents):
        if read_bindings(candidate).found:
            return candidate
        if (candidate / ".git").exists():
            return candidate
    return start


HELP = """\
Usage:
  sdlc-tools bindings [<repo>]

Read the `### Dev flow bindings` table from CLAUDE.md, then AGENTS.md: the
nearest file at or above <repo> that holds the section, searching no higher
than the repository root. A nested AGENTS.md without it is passed over.

Arguments:
  <repo>  A path inside the repository. Default: the current directory.

Output:
  JSON on stdout:
    found    true when a Dev flow bindings section exists
    file     CLAUDE.md or AGENTS.md, the file it came from; null if none
    rows     every row, label to value, as written. An absent row is
             missing from this object
    unknown  the labels whose value is the literal `unknown`

Exit codes:
  0  Printed. A missing section is `found: false`, not an error.
  1  Not used: this command makes no gh or git call.
  2  Wrong call: an unknown option, or more than one <repo>.

Example:
  uv run --project "$T" sdlc-tools bindings .
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "file": {"type": ["string", "null"], "enum": ["CLAUDE.md", "AGENTS.md", None]},
        "rows": {"type": "object", "additionalProperties": {"type": "string"}},
        "unknown": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["found", "file", "rows", "unknown"],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    parsed = parse("bindings", args, optional=("repo",))
    start = Path(parsed.positionals[0]).resolve() if parsed.positionals else Path.cwd()
    print(json.dumps(read_bindings(repo_root(start)).as_json(), indent=2))
    return 0
