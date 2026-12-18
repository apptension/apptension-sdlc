"""Shared pull-request body parsing: visible lines, sections, tier and SHA tokens."""

from __future__ import annotations

import re

_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_TIER_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*tier:\*\*|\*\*tier\*\*\s*:|tier\s*:)\s*(.+?)\s*$",
    re.IGNORECASE,
)
_TIER_VALUE = re.compile(
    r"^(?:[`*_]+)?(composes|extends|one-way\s+door)(?:[`*_]+)?(?=$|[\s,.;:—–\-])",
    re.IGNORECASE,
)
_TIER_WORD = re.compile(r"\b(composes|extends|one-way\s+door)\b", re.IGNORECASE)
_SHA_TOKEN = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{7,40})(?![0-9a-fA-F])")
_DIRTY_MARKER = re.compile(r"uncommitted\s+changes\s+present", re.IGNORECASE)


def _strip_html_comment_line(line: str, in_comment: bool) -> tuple[str, bool]:
    """Return `(visible_text, in_comment)` after stripping `<!-- ... -->` spans."""
    out: list[str] = []
    pos = 0
    while pos < len(line):
        if in_comment:
            end = line.find("-->", pos)
            if end == -1:
                return "".join(out), True
            pos = end + 3
            in_comment = False
        else:
            start = line.find("<!--", pos)
            if start == -1:
                out.append(line[pos:])
                break
            out.append(line[pos:start])
            pos = start + 4
            in_comment = True
    return "".join(out), in_comment


def visible_lines(text: str) -> list[str]:
    """Lines of `text` outside fenced code blocks and HTML comments."""
    kept: list[str] = []
    fence: str | None = None
    in_comment = False
    for line in text.replace("\r\n", "\n").split("\n"):
        found = _FENCE.match(line)
        if fence is not None:
            if (
                found
                and found.group(1)[0] == fence[0]
                and len(found.group(1)) >= len(fence)
                and not line[found.end() :].strip()
            ):
                fence = None
            continue
        if not in_comment and found:
            fence = found.group(1)
            continue
        visible, in_comment = _strip_html_comment_line(line, in_comment)
        kept.append(visible)
    return kept


def extract_sections(body: str, heading_name: str) -> list[list[str]]:
    """Every section under a markdown heading matching `heading_name` (case-insensitive)."""
    target = heading_name.strip().lower().replace("&amp;", "&")
    sections: list[list[str]] = []
    current: list[str] | None = None
    section_level = 0
    for line in visible_lines(body):
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip().lower().replace("&amp;", "&")
            if current is not None and level <= section_level:
                sections.append(current)
                current = None
            if title == target:
                if current is not None:
                    sections.append(current)
                current = []
                section_level = level
            continue
        if current is not None:
            current.append(line)
    if current is not None:
        sections.append(current)
    return sections


def parse_tier(body: str) -> tuple[str | None, str | None]:
    """`(tier, error_reason)` from the `Merge danger & rollback` section of `body`."""
    sections = extract_sections(body, "merge danger & rollback")
    if not sections:
        return None, "tier: PR body has no `Merge danger & rollback` section"
    if len(sections) > 1:
        return None, "tier: PR body has multiple `Merge danger & rollback` sections"

    tier_lines = [m.group(1) for line in sections[0] if (m := _TIER_LINE.match(line))]
    if not tier_lines:
        return None, "tier: `Merge danger & rollback` section has no `Tier:` line"
    if len(tier_lines) > 1:
        return None, "tier: `Merge danger & rollback` section has multiple `Tier:` lines"

    match = _TIER_VALUE.match(tier_lines[0])
    if not match:
        return (
            None,
            f"tier: unrecognized reversibility tier in `Merge danger & rollback`: {tier_lines[0]!r}",
        )
    raw = re.sub(r"\s+", " ", match.group(1).strip().lower())
    tail = tier_lines[0][match.end() :]
    if any(
        re.sub(r"\s+", " ", other.group(1).strip().lower()) != raw
        for other in _TIER_WORD.finditer(tail)
    ):
        return (
            None,
            (
                f"tier: ambiguous reversibility tier in `Merge danger & rollback`: "
                f"{tier_lines[0]!r}; name exactly one tier on the `Tier:` line and put "
                "comparisons with other tiers in the rollback text below"
            ),
        )
    canonical = {
        "composes": "Composes",
        "extends": "Extends",
        "one-way door": "One-way door",
    }[raw]
    return canonical, None


def has_dirty_marker(lines: list[str]) -> bool:
    """Whether any visible line reports uncommitted changes present."""
    return any(_DIRTY_MARKER.search(line) for line in lines)


def extract_shas(lines: list[str], *, reject_dirty: bool = True) -> list[str]:
    """Unique lowercased 7-40 hex SHA tokens in order of appearance on visible lines.

    When `reject_dirty` is True, lines containing a dirty-tree notice (such as
    `uncommitted changes present`) are skipped so dirty runs are never accepted as proof.
    Tokens consisting solely of decimal digits (such as dates or issue numbers) are ignored
    unless at least 40 characters long.
    """
    seen: set[str] = set()
    found: list[str] = []
    for line in lines:
        if reject_dirty and _DIRTY_MARKER.search(line):
            continue
        for match in _SHA_TOKEN.finditer(line):
            token = match.group(1).lower()
            if token.isdigit() and len(token) < 40:
                continue
            if token not in seen:
                seen.add(token)
                found.append(token)
    return found
