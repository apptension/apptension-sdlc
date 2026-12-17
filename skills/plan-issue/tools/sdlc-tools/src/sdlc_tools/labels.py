"""The label line of an agent comment, and the Plan handoff it may carry.

A comment's label line is its first line. When the comment opens with a
`> [!NOTE]` attribution note, the label line is the first line after the
note's quoted lines and the blank lines below them. A bold label such as
`**Scope refined**` matches anywhere on that line, so a marker such as Jira's
`:claude:` may sit before it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime

_PART = re.compile(r"\*\*Plan handoff\*\*\s*·\s*part\s+(\d+)\s*/\s*(\d+)")
_SUMMARY = re.compile(
    r"^<details><summary>(Spec and plan|Approved design|Approved plan)"
    r"(, part \d+ of \d+)?</summary>\s*$"
)


# A part holds about 65,000 characters, so 100 parts is far past any plan.
MAX_PARTS = 100


@dataclass(frozen=True)
class Comment:
    body: str
    created_at: str
    url: str


@dataclass(frozen=True)
class Handoff:
    text: str
    url: str
    created_at: str
    parts: int
    missing_parts: list[int] = field(default_factory=list)


# What `when` returns for a time it cannot read: earlier than any real comment.
UNKNOWN_TIME = datetime.min.replace(tzinfo=UTC)


def when(stamp: str) -> datetime:
    """A comment's creation time, from GitHub's `...Z` or Jira's `...+0100` form."""
    text = stamp.strip().replace("Z", "+00:00")
    if re.search(r"[+-]\d{4}$", text):
        text = text[:-2] + ":" + text[-2:]
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return UNKNOWN_TIME
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _lines(body: str) -> list[str]:
    return body.replace("\r\n", "\n").split("\n")


def label_line(body: str) -> str:
    lines = _lines(body)
    i = 0
    if lines and lines[0].strip().startswith("> [!NOTE]"):
        while i < len(lines) and lines[i].startswith(">"):
            i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
    return lines[i] if i < len(lines) else ""


def has_label(body: str, label: str) -> bool:
    return f"**{label}**" in label_line(body)


def newest(comments: Iterable[Comment], label: str) -> Comment | None:
    matches = [c for c in comments if has_label(c.body, label)]
    return max(matches, key=lambda c: when(c.created_at), default=None)


def _part_of(comment: Comment) -> tuple[int, int] | None:
    match = _PART.search(label_line(comment.body))
    if not match:
        return None
    # A malformed marker, such as part 2/1, or a total no real handoff
    # reaches, reads as no part at all. The digit count is checked first, so
    # a number too long for int() never reaches it.
    if len(match.group(1)) > 3 or len(match.group(2)) > 3:
        return None
    index, total = int(match.group(1)), int(match.group(2))
    return (index, total) if 1 <= index <= total <= MAX_PARTS else None


def unwrap(body: str) -> str:
    """Drop the collapse a Plan handoff part was posted in, keep everything else."""
    lines = _lines(body)
    start = next((i for i, line in enumerate(lines) if _SUMMARY.match(line)), None)
    if start is None:
        return "\n".join(lines).strip("\n")
    end = next(
        (i for i in range(len(lines) - 1, start, -1) if lines[i].strip() == "</details>"),
        None,
    )
    kept = [line for i, line in enumerate(lines) if i != start and i != end]
    return "\n".join(kept).strip("\n")


def collect_handoff(comments: Iterable[Comment]) -> Handoff | None:
    comments = list(comments)
    head = newest(comments, "Plan handoff")
    if head is None:
        return None
    part = _part_of(head)
    if part is None:
        return Handoff(unwrap(head.body), head.url, head.created_at, parts=1)
    total = part[1]
    parts = [(found, c) for c in comments if (found := _part_of(c)) and found[1] == total]
    # The newest part 1 opens the newest posting; a part from an older posting
    # never fills a gap in it.
    firsts = [
        c for (index, _), c in parts if index == 1 and when(c.created_at) <= when(head.created_at)
    ]
    anchor = max(firsts, key=lambda c: when(c.created_at), default=None)
    by_index: dict[int, Comment] = {}
    for (index, _), comment in parts:
        if anchor is not None and when(comment.created_at) < when(anchor.created_at):
            continue
        current = by_index.get(index)
        if current is None or when(comment.created_at) < when(current.created_at):
            by_index[index] = comment
    missing = [i for i in range(1, total + 1) if i not in by_index]
    ordered = [by_index[i] for i in range(1, total + 1) if i in by_index]
    first = by_index.get(1, ordered[0])
    text = "\n\n".join(unwrap(c.body) for c in ordered)
    return Handoff(text, first.url, first.created_at, parts=total, missing_parts=missing)
