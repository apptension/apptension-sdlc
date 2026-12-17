"""`sdlc-tools pr auto-merge check`: deterministic policy gate for auto-merging a pull request.

Reads the repo's Dev flow bindings (`Auto-merge`), client overlay (`.ai/sdlc/overlay.yaml`
and why notes), installed asset record (`.ai/sdlc/installed.json`), and either a GitHub
pull request via `gh` or a local git diff via `--base`. Prints a JSON verdict (`qualifies`
or `refused`) with one reason per failed rule. Anything unreadable is a refusal.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import stat
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import jsontext, overlay, system_diff
from .bindings import FILES as BINDINGS_FILES
from .bindings import read_bindings, repo_root
from .cliargs import parse
from .errors import ToolError, UsageError
from .github import gh_json, gh_try, gh_try_exact
from .install_record import INSTALLED_PATH, read_installed
from .overlay import AUTO_MERGE_SCHEMA, AutoMerge, glob_match
from .pr import PullRef, parse_ref
from .tracker import _origin_url, origin_slug

BUILTIN_NEVER_PATTERNS: tuple[str, ...] = (
    ".ai/sdlc/**",
    "CLAUDE.md",
    "AGENTS.md",
    "VISION.md",
    "CONVENTIONS.md",
    "REVIEW.md",
    ".github/workflows/**",
    ".github/actions/**",
)

TEST_FILE_PATTERNS: tuple[str, ...] = (
    "**/*.test.*",
    "**/*.spec.*",
    "**/test_*.py",
    "**/*_test.py",
    "**/*_test.go",
    "**/*Test.java",
    "**/*Tests.java",
)
TEST_DIR_SEGMENTS: frozenset[str] = frozenset({"test", "tests", "__tests__"})

SKIP_MARKER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (".skip", re.compile(r"\.skip")),
    (".only", re.compile(r"\.only")),
    (".todo", re.compile(r"\.todo")),
    (".fails", re.compile(r"\.fails")),
    ("xit(", re.compile(r"(?<![A-Za-z0-9_])xit\(")),
    ("xdescribe(", re.compile(r"(?<![A-Za-z0-9_])xdescribe\(")),
    ("@pytest.mark.skip", re.compile(r"@pytest\.mark\.skip")),
    ("@pytest.mark.xfail", re.compile(r"@pytest\.mark\.xfail")),
    ("pytest.xfail(", re.compile(r"\bpytest\.xfail\(")),
    ("pytest.importorskip(", re.compile(r"\bpytest\.importorskip\(")),
    ("@unittest.skip", re.compile(r"@unittest\.skip")),
    (".Skip(", re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\.Skip\(")),
    (".SkipNow(", re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\.SkipNow\(")),
    (".Skipf(", re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\.Skipf\(")),
)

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
_COMMIT_TITLE = re.compile(r"^\s*([a-zA-Z][a-zA-Z0-9_-]*)(?:\(([^()\r\n]+)\))?(!)?:\s+(.+?)\s*$")
_BINARY_FILES = re.compile(r"^Binary files .+ differ$")
_GIT_BINARY_PATCH = "GIT binary patch"
_INDEX_MODE = re.compile(r"^index [0-9a-f]+\.\.[0-9a-f]+ ([0-9]{6})$")
_BARE_PR_NUMBER = re.compile(r"^#?(\d+)$")
_C_ESCAPES = {
    "\\": b"\\",
    '"': b'"',
    "t": b"\t",
    "n": b"\n",
    "r": b"\r",
    "b": b"\b",
    "f": b"\f",
    "a": b"\a",
    "v": b"\v",
}
_RAW_STATUS = {
    "A": "added",
    "D": "removed",
    "M": "modified",
    "T": "typechange",
    "R": "renamed",
    "C": "copied",
}


@dataclass(frozen=True)
class ChangedFile:
    path: str
    old_path: str | None
    status: str
    old_mode: str | None
    new_mode: str | None
    added_lines: tuple[str, ...] = ()
    mode_known: bool = True
    content_changed: bool = True
    binary: bool = False


@dataclass(frozen=True)
class CheckInput:
    head: str
    title: str
    body: str
    files: list[ChangedFile]
    file_count: int
    line_count: int
    diff_error: str | None = None


@dataclass
class _DiffEntry:
    old_path: str
    new_path: str
    status: str = "modified"
    old_mode: str | None = None
    new_mode: str | None = None
    added_lines: list[str] = field(default_factory=list)
    in_hunk: bool = False
    binary: bool = False

    def freeze(self) -> ChangedFile:
        prev = self.old_path if self.old_path and self.old_path != self.new_path else None
        return ChangedFile(
            path=self.new_path,
            old_path=prev,
            status=self.status,
            old_mode=self.old_mode,
            new_mode=self.new_mode,
            added_lines=tuple(self.added_lines),
            mode_known=self.old_mode is not None or self.new_mode is not None,
            binary=self.binary,
        )


# --- path and text helpers -----------------------------------------------


def _normalise_path(raw: str) -> str | None:
    text = raw.replace("\\", "/")
    if not text or text.startswith("/"):
        return None
    normal = posixpath.normpath(text)
    if normal in (".", "..") or normal.startswith("../"):
        return None
    return normal


def is_test_file(path: str, extra_patterns: tuple[str, ...] = ()) -> bool:
    """Heuristic test-file detection by file name, directory segments and extra globs."""
    parts = [part for part in path.split("/") if part]
    if any(segment in TEST_DIR_SEGMENTS for segment in parts[:-1]):
        return True
    return any(glob_match(pattern, path) for pattern in (*TEST_FILE_PATTERNS, *extra_patterns))


def is_snapshot_file(path: str) -> bool:
    parts = [part for part in path.split("/") if part]
    if "__snapshots__" in parts[:-1]:
        return True
    return glob_match("**/*.snap", path)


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


def _visible_lines(text: str) -> list[str]:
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


def _extract_sections(body: str, heading_name: str) -> list[list[str]]:
    """Every section under a markdown heading matching `heading_name` (case-insensitive)."""
    sections: list[list[str]] = []
    current: list[str] | None = None
    section_level = 0
    for line in _visible_lines(body):
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip().lower().replace("&amp;", "&")
            if current is not None and level <= section_level:
                sections.append(current)
                current = None
            if title == heading_name:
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
    sections = _extract_sections(body, "merge danger & rollback")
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


def parse_commit_title(title: str) -> tuple[str, bool] | None:
    """`(lowercased type, has a breaking "!")` from a Conventional Commit `title`, or None."""
    match = _COMMIT_TITLE.match(title)
    if not match:
        return None
    scope = match.group(2)
    if scope is not None and not scope.strip():
        return None
    return match.group(1).lower(), match.group(3) is not None


# --- unified diff parsing ------------------------------------------------


def _unquote_git_path(token: str) -> str:
    if not (len(token) >= 2 and token[0] == '"' and token[-1] == '"'):
        return token
    inner = token[1:-1]
    out = bytearray()
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch != "\\" or i + 1 >= len(inner):
            out.extend(ch.encode("utf-8"))
            i += 1
            continue
        nxt = inner[i + 1]
        if nxt in _C_ESCAPES:
            out.extend(_C_ESCAPES[nxt])
            i += 2
        elif (
            i + 3 < len(inner)
            and nxt in "0123"
            and inner[i + 2] in "01234567"
            and inner[i + 3] in "01234567"
        ):
            out.append(int(inner[i + 1 : i + 4], 8))
            i += 4
        else:
            out.extend(nxt.encode("utf-8"))
            i += 2
    return out.decode("utf-8", errors="replace")


def _strip_ab_prefix(path: str, prefix: str) -> str:
    return path.removeprefix(prefix) if path.startswith(prefix) else path


def _read_diff_token(text: str, pos: int) -> tuple[str, int]:
    if pos < len(text) and text[pos] == '"':
        i = pos + 1
        while i < len(text):
            if text[i] == "\\" and i + 1 < len(text):
                i += 2
            elif text[i] == '"':
                return _unquote_git_path(text[pos : i + 1]), i + 1
            else:
                i += 1
        return _unquote_git_path(text[pos:]), len(text)
    end = text.find(" ", pos)
    if end == -1:
        return text[pos:], len(text)
    return text[pos:end], end


def _parse_diff_git_header(rest: str) -> tuple[str, str]:
    if rest.startswith('"') or ' "' in rest:
        first, pos = _read_diff_token(rest, 0)
        while pos < len(rest) and rest[pos] == " ":
            pos += 1
        second, _ = _read_diff_token(rest, pos)
        return _strip_ab_prefix(first, "a/"), _strip_ab_prefix(second, "b/")
    if rest.startswith("a/") and (len(rest) - 1) % 2 == 0:
        mid = (len(rest) - 1) // 2
        if rest[mid] == " " and rest[mid + 1 :].startswith("b/") and rest[2:mid] == rest[mid + 3 :]:
            path = rest[2:mid]
            return path, path
    if rest.startswith("a/") and rest.count(" b/") == 1:
        left, right = rest.split(" b/", 1)
        return left[2:], right
    parts = rest.split(" ", 1)
    if len(parts) == 2:
        return _strip_ab_prefix(parts[0], "a/"), _strip_ab_prefix(parts[1], "b/")
    return _strip_ab_prefix(rest, "a/"), _strip_ab_prefix(rest, "b/")


def _apply_header_line(entry: _DiffEntry, raw_line: str) -> None:
    if raw_line.startswith("@@ "):
        entry.in_hunk = True
    elif raw_line == _GIT_BINARY_PATCH or _BINARY_FILES.match(raw_line):
        entry.binary = True
    elif raw_line.startswith("old mode "):
        entry.old_mode = raw_line[len("old mode ") :].strip()
    elif raw_line.startswith("new mode "):
        entry.new_mode = raw_line[len("new mode ") :].strip()
    elif raw_line.startswith("new file mode "):
        entry.status = "added"
        entry.old_mode = None
        entry.new_mode = raw_line[len("new file mode ") :].strip()
    elif raw_line.startswith("deleted file mode "):
        entry.status = "removed"
        entry.old_mode = raw_line[len("deleted file mode ") :].strip()
        entry.new_mode = None
    elif raw_line.startswith("rename from "):
        entry.old_path = _unquote_git_path(raw_line[len("rename from ") :])
        entry.status = "renamed"
    elif raw_line.startswith("rename to "):
        entry.new_path = _unquote_git_path(raw_line[len("rename to ") :])
        entry.status = "renamed"
    elif raw_line.startswith("copy from "):
        entry.old_path = _unquote_git_path(raw_line[len("copy from ") :])
        entry.status = "copied"
    elif raw_line.startswith("copy to "):
        entry.new_path = _unquote_git_path(raw_line[len("copy to ") :])
        entry.status = "copied"
    elif raw_line.startswith("--- "):
        target = _unquote_git_path(raw_line[4:].split("\t", 1)[0])
        if target != "/dev/null":
            entry.old_path = _strip_ab_prefix(target, "a/")
    elif raw_line.startswith("+++ "):
        target = _unquote_git_path(raw_line[4:].split("\t", 1)[0])
        if target != "/dev/null":
            entry.new_path = _strip_ab_prefix(target, "b/")
    else:
        index_match = _INDEX_MODE.match(raw_line)
        if index_match and entry.old_mode is None and entry.new_mode is None:
            entry.old_mode = index_match.group(1)
            entry.new_mode = index_match.group(1)


def parse_unified_diff(text: str) -> list[ChangedFile]:
    """Parse a git unified diff into ChangedFile entries (paths, modes, binary flag, added lines)."""
    files: list[ChangedFile] = []
    current: _DiffEntry | None = None
    # Git ends a record with `\n` only: `splitlines()` would also break inside a changed line.
    for raw_line in text.split("\n"):
        if raw_line.startswith("diff --git "):
            if current is not None:
                files.append(current.freeze())
            a_path, b_path = _parse_diff_git_header(raw_line[len("diff --git ") :])
            current = _DiffEntry(old_path=a_path, new_path=b_path)
            continue
        if current is None:
            continue
        if not current.in_hunk:
            _apply_header_line(current, raw_line)
        elif raw_line.startswith("+"):
            current.added_lines.append(raw_line[1:])
    if current is not None:
        files.append(current.freeze())
    return files


# --- reading inputs (PR mode via gh, local mode via git) -----------------


def _int_field(data: dict[str, Any], key: str, source: str) -> int:
    value = data.get(key)
    if type(value) is not int or value < 0:
        raise ToolError(f"{source} returned invalid `{key}`: {value!r}")
    return value


def _resolve_pure_rename_mode(pull: PullRef, head: str, entry: ChangedFile) -> ChangedFile:
    """Resolve mode for a 100%-similarity rename whose unified diff omitted mode lines."""
    encoded = quote(entry.path, safe="/")
    result = gh_try("api", f"repos/{pull.slug}/contents/{encoded}?ref={head}")
    if result.returncode != 0:
        return entry
    try:
        payload = jsontext.loads(result.stdout)
    except ValueError:
        return entry
    if not isinstance(payload, dict):
        return entry
    kind = payload.get("type")
    modes = {"symlink": "120000", "submodule": "160000", "file": "100644"}
    if kind in modes:
        mode = modes[kind]
        return replace(entry, old_mode=mode, new_mode=mode, mode_known=True)
    return entry


@dataclass(frozen=True)
class _PrMetadata:
    title: str
    body: str
    head: str
    base: str
    changed_files: int
    additions: int
    deletions: int


def _read_pr_metadata(pull: PullRef, source: str) -> _PrMetadata:
    data = gh_json("api", f"repos/{pull.slug}/pulls/{pull.number}")
    title = data.get("title")
    body = data.get("body")
    head_obj = data.get("head")
    base_obj = data.get("base")
    if not isinstance(title, str):
        raise ToolError(f"{source} returned non-string `title`")
    if body is not None and not isinstance(body, str):
        raise ToolError(f"{source} returned non-string `body`")
    if (
        not isinstance(head_obj, dict)
        or not isinstance(head_obj.get("sha"), str)
        or not head_obj["sha"]
    ):
        raise ToolError(f"{source} returned no `head.sha`")
    if (
        not isinstance(base_obj, dict)
        or not isinstance(base_obj.get("sha"), str)
        or not base_obj["sha"]
    ):
        raise ToolError(f"{source} returned no `base.sha`")
    return _PrMetadata(
        title=title,
        body=body or "",
        head=head_obj["sha"],
        base=base_obj["sha"],
        changed_files=_int_field(data, "changed_files", source),
        additions=_int_field(data, "additions", source),
        deletions=_int_field(data, "deletions", source),
    )


def read_pr_input(pull: PullRef) -> CheckInput:
    source = f"gh api repos/{pull.slug}/pulls/{pull.number}"
    before = _read_pr_metadata(pull, source)

    diff_result = gh_try_exact(
        "api",
        f"repos/{pull.slug}/pulls/{pull.number}",
        "-H",
        "Accept: application/vnd.github.v3.diff",
    )
    if diff_result.returncode != 0:
        detail = (diff_result.stderr or diff_result.stdout).strip()
        lowered = detail.lower()
        if "406" in lowered or "too_large" in lowered or "diff exceeded" in lowered:
            return CheckInput(
                head=before.head,
                title=before.title,
                body=before.body,
                files=[],
                file_count=before.changed_files,
                line_count=before.additions + before.deletions,
                diff_error=f"diff: GitHub refused to return the PR diff ({detail})",
            )
        raise ToolError(f"{source} diff failed: {detail}")

    files = parse_unified_diff(diff_result.stdout)
    resolved = [
        _resolve_pure_rename_mode(pull, before.head, entry)
        if not entry.mode_known and entry.status == "renamed"
        else entry
        for entry in files
    ]
    after = _read_pr_metadata(pull, source)
    errors: list[str] = []
    changed_fields = [
        name
        for name in ("head", "base", "title", "body", "changed_files", "additions", "deletions")
        if getattr(before, name) != getattr(after, name)
    ]
    if changed_fields:
        errors.append(
            f"diff: pull request changed during the check ({', '.join(changed_fields)} changed)"
        )
    if len(resolved) != before.changed_files:
        errors.append(
            f"diff: read {len(resolved)} of {before.changed_files} changed files; "
            "incomplete diff is refused"
        )
    return CheckInput(
        head=before.head,
        title=before.title,
        body=before.body,
        files=resolved,
        file_count=before.changed_files,
        line_count=before.additions + before.deletions,
        diff_error="; ".join(errors) if errors else None,
    )


def _git_text(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    except OSError as exc:
        raise ToolError(f"git {' '.join(args)} failed: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ToolError(f"git {' '.join(args)} failed: {detail}")
    try:
        # Decoded here because text mode would turn a `\r` inside a line into a line break.
        return result.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ToolError(f"git {' '.join(args)} printed output that is not UTF-8") from exc


def _parse_git_raw(output: str) -> list[ChangedFile]:
    tokens = output.split("\0")
    files: list[ChangedFile] = []
    i = 0
    while i < len(tokens):
        meta = tokens[i]
        i += 1
        if not meta:
            continue
        if not meta.startswith(":"):
            raise ToolError(f"unexpected `git diff --raw` record: {meta!r}")
        parts = meta[1:].split(" ")
        if len(parts) < 5:
            raise ToolError(f"malformed `git diff --raw` record: {meta!r}")
        raw_old, raw_new, old_oid, new_oid, raw_status = parts[:5]
        code = raw_status[0]
        status = _RAW_STATUS.get(code, "modified")
        if code in ("R", "C"):
            if i + 1 >= len(tokens):
                raise ToolError("truncated `git diff --raw` rename record")
            old_path, new_path = tokens[i], tokens[i + 1]
            i += 2
        else:
            if i >= len(tokens):
                raise ToolError("truncated `git diff --raw` path record")
            old_path, new_path = None, tokens[i]
            i += 1
        files.append(
            ChangedFile(
                path=new_path,
                old_path=old_path if old_path and old_path != new_path else None,
                status=status,
                old_mode=None if raw_old == "000000" else raw_old,
                new_mode=None if raw_new == "000000" else raw_new,
                mode_known=True,
                content_changed=old_oid != new_oid,
            )
        )
    return files


def _parse_git_numstat(output: str) -> tuple[int, frozenset[str]]:
    """`(added + deleted lines, paths git reads as binary)`; a rename gives its new path."""
    tokens = output.split("\0")
    total = 0
    binary: set[str] = set()
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if not entry:
            continue
        parts = entry.split("\t", 2)
        if len(parts) < 3:
            continue
        added, deleted, path = parts
        if path == "":
            if i + 1 >= len(tokens):
                raise ToolError("truncated `git diff --numstat` rename record")
            path = tokens[i + 1]
            i += 2
        if added == "-" and deleted == "-":
            binary.add(path)
        if added.isdigit():
            total += int(added)
        if deleted.isdigit():
            total += int(deleted)
    return total, frozenset(binary)


def _enclosing_git_root(start: Path) -> Path | None:
    resolved = start.resolve()
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")
    }
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=resolved,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except OSError as exc:
        raise ToolError(f"git rev-parse --show-toplevel failed: {exc}") from exc
    if result.returncode == 0 and result.stdout.strip():
        return Path(result.stdout.strip()).resolve()
    stderr = result.stderr.strip().lower()
    if "not a git repository" in stderr or "must be run in a work tree" in stderr:
        return None
    raise ToolError(f"git rev-parse --show-toplevel failed: {result.stderr.strip()}")


def _nested_policy_root(root: Path) -> str | None:
    """Relative path from the enclosing git root when `root` is nested below it."""
    resolved = root.resolve()
    git_root = _enclosing_git_root(resolved)
    if git_root is None or git_root == resolved:
        return None
    return resolved.relative_to(git_root).as_posix()


def read_local_input(
    root: Path, base: str, title: str, body: str, extra_tests: tuple[str, ...]
) -> CheckInput:
    git_cwd = _enclosing_git_root(root) or root
    head = _git_text(git_cwd, "rev-parse", "HEAD").strip()
    base_sha = _git_text(git_cwd, "rev-parse", "--verify", f"{base}^{{commit}}").strip()
    # Every diff below reads these two commits, so a ref that moves midway changes none of them.
    commits = f"{base_sha}...{head}"
    raw_out = _git_text(
        git_cwd, "diff", "--raw", "-M", "-z", "--no-ext-diff", "--no-textconv", commits
    )
    files = _parse_git_raw(raw_out)
    numstat_out = _git_text(
        git_cwd, "diff", "--numstat", "-M", "-z", "--no-ext-diff", "--no-textconv", commits
    )
    line_count, binary_paths = _parse_git_numstat(numstat_out)
    # `--numstat` marks a pure rename of a binary too; a unified diff does not.
    files = [
        replace(entry, binary=entry.content_changed and entry.path in binary_paths)
        for entry in files
    ]

    test_entries = [
        entry
        for entry in files
        if entry.status != "removed" and is_test_file(entry.path, extra_tests)
    ]
    test_targets = sorted({entry.path for entry in test_entries})
    diff_error = None
    if test_targets:
        pathspecs = sorted(
            {
                path
                for entry in test_entries
                for path in (entry.path, entry.old_path)
                if path is not None
            }
        )
        diff_text = _git_text(
            git_cwd,
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--unified=0",
            "-M",
            commits,
            "--",
            *(f":(literal){path}" for path in pathspecs),
        )
        added_by_path = {entry.path: entry.added_lines for entry in parse_unified_diff(diff_text)}
        missing = [path for path in test_targets if path not in added_by_path]
        if missing:
            diff_error = f"diff: could not read local diff for test file(s): {', '.join(missing)}"
        files = [replace(entry, added_lines=added_by_path.get(entry.path, ())) for entry in files]

    return CheckInput(
        head=head,
        title=title,
        body=body,
        files=files,
        file_count=len(files),
        line_count=line_count,
        diff_error=diff_error,
    )


# --- rule evaluation -----------------------------------------------------


def _safe_repo_root(start: Path) -> Path:
    """Repo root even when CLAUDE.md or AGENTS.md is unreadable."""
    try:
        return repo_root(start)
    except (OSError, UnicodeDecodeError):
        for candidate in (start, *start.parents):
            if (candidate / ".git").exists():
                return candidate
        return start


def _safe_parse_ref(ref: str, repo: Path, root: Path) -> PullRef:
    try:
        return parse_ref(ref, repo)
    except (OSError, UnicodeDecodeError):
        match = _BARE_PR_NUMBER.match(ref.strip())
        if not match:
            raise
        slug = origin_slug(_origin_url(root))
        if slug is None:
            raise UsageError(
                f"{ref} names no repository, and this checkout has no GitHub `origin` remote",
                "pass the pull request's URL, or owner/repo#N",
            ) from None
        return PullRef(slug[0], slug[1], int(match.group(1)))


def _check_binding(root: Path, reasons: list[str]) -> None:
    try:
        found = read_bindings(root)
    except (OSError, UnicodeDecodeError) as exc:
        reasons.append(f"binding: cannot read Dev flow bindings file ({exc})")
        return
    if not found.found:
        reasons.append("binding: no Dev flow bindings section found (`Auto-merge` must be `on`)")
        return
    try:
        setting = found.auto_merge()
    except ValueError as exc:
        reasons.append(f"binding: {exc}")
        return
    if setting != "on":
        reasons.append(f"binding: `Auto-merge` is `{setting}` (must be `on`)")


def _check_tier(body: str, policy: AutoMerge, reasons: list[str]) -> str | None:
    tier, tier_err = parse_tier(body)
    if tier_err is not None or tier is None:
        reasons.append(tier_err or "tier: PR body has no valid reversibility tier")
        return None
    if tier == "One-way door":
        reasons.append("tier: `One-way door` never qualifies for auto-merge")
    elif tier == "Extends" and policy.ceiling != "extends":
        reasons.append(f"tier: `Extends` exceeds auto_merge ceiling `{policy.ceiling}`")
    return tier


def _check_title(title: str, policy: AutoMerge, reasons: list[str]) -> None:
    parsed = parse_commit_title(title)
    if parsed is None:
        reasons.append("title: PR title has no Conventional Commit type")
        return
    commit_type, breaking = parsed
    if commit_type in policy.blocked_types:
        blocked = ", ".join(policy.blocked_types)
        reasons.append(
            f"title: Conventional Commit type `{commit_type}` is in blocked_types ({blocked})"
        )
    if breaking and policy.block_breaking:
        reasons.append(
            "title: breaking change (`!` in the title) needs a human merge "
            "(auto_merge.block_breaking)"
        )


def _collect_touched_paths(files: list[ChangedFile], reasons: list[str]) -> list[str]:
    touched: list[str] = []
    bad_paths: list[str] = []
    for entry in files:
        candidates = (entry.path, entry.old_path) if entry.old_path else (entry.path,)
        for raw in candidates:
            normal = _normalise_path(raw)
            if normal is None:
                bad_paths.append(raw)
            else:
                touched.append(normal)
    if bad_paths:
        listed = ", ".join(sorted(set(bad_paths)))
        reasons.append(f"paths: unreadable or out-of-repo path(s): {listed}")
    return sorted(set(touched))


def _check_pattern_hits(
    paths: list[str], patterns: Iterable[str], prefix: str, reasons: list[str]
) -> None:
    pattern_tuple = tuple(patterns)
    hits = [path for path in paths if any(glob_match(pat, path) for pat in pattern_tuple)]
    if hits:
        reasons.append(f"{prefix}: {', '.join(hits)}")


def _check_why_co_changes(loaded: overlay.Loaded, paths: list[str], reasons: list[str]) -> None:
    path_set = set(paths)
    why_hits: list[str] = []
    for note in sorted(loaded.notes.values(), key=lambda n: n.id):
        if note.file not in path_set:
            continue
        covered = [path for path in paths if any(glob_match(pat, path) for pat in note.paths)]
        if covered:
            why_hits.append(f"{note.id} ({', '.join(covered)})")
    if why_hits:
        reasons.append(f"why note: changed path(s) alongside their why note: {'; '.join(why_hits)}")


def _check_paths(
    root: Path,
    loaded: overlay.Loaded,
    files: list[ChangedFile],
    reasons: list[str],
    *,
    sdlc_accessible: bool = True,
) -> list[str]:
    if not sdlc_accessible:
        installed_paths: tuple[str, ...] = ()
    else:
        try:
            installed, installed_problems = read_installed(root)
        except OSError as exc:
            installed, installed_problems = None, [str(exc)]
        if installed is None or installed_problems:
            detail = "; ".join(installed_problems) or "unreadable"
            if not any(INSTALLED_PATH in existing for existing in reasons):
                reasons.append(f"never: cannot read {INSTALLED_PATH} ({detail})")
            installed_paths = ()
        else:
            installed_paths = tuple(sorted(installed))

    paths = _collect_touched_paths(files, reasons)
    _check_pattern_hits(
        paths,
        (*BUILTIN_NEVER_PATTERNS, *installed_paths),
        "never: changed built-in never path(s)",
        reasons,
    )
    _check_pattern_hits(
        paths,
        (entry.path for entry in loaded.protected),
        "protected: changed overlay protected path(s)",
        reasons,
    )
    _check_pattern_hits(
        paths,
        (entry.path for entry in loaded.auto_merge.never),
        "auto_merge.never: changed overlay never path(s)",
        reasons,
    )
    for key in ("contracts", "migrations"):
        declared = loaded.system_diff.get(key)
        patterns = system_diff.DEFAULT_PATTERNS[key] if declared is None else declared
        _check_pattern_hits(paths, patterns, f"{key}: changed {key} path(s)", reasons)
    _check_why_co_changes(loaded, paths, reasons)
    return paths


def _added_skip_markers(lines: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for line in lines:
        for label, pattern in SKIP_MARKER_PATTERNS:
            if pattern.search(line) and label not in found:
                found.append(label)
    return found


def _mode_violation(entry: ChangedFile, norm_path: str) -> tuple[str, str] | None:
    if not entry.mode_known:
        return "unknown", norm_path
    if "120000" in (entry.old_mode, entry.new_mode):
        return "symlink", norm_path
    if "160000" in (entry.old_mode, entry.new_mode):
        return "submodule", norm_path
    if (
        entry.old_mode is not None
        and entry.new_mode is not None
        and entry.old_mode != entry.new_mode
    ):
        return "file-mode", f"{norm_path} ({entry.old_mode} -> {entry.new_mode})"
    return None


def _deleted_test_label(
    entry: ChangedFile, norm_path: str, extra_tests: tuple[str, ...]
) -> str | None:
    if entry.status == "removed" and is_test_file(norm_path, extra_tests):
        return norm_path
    norm_old = _normalise_path(entry.old_path) if entry.old_path else None
    if (
        entry.status == "renamed"
        and norm_old is not None
        and is_test_file(norm_old, extra_tests)
        and not is_test_file(norm_path, extra_tests)
    ):
        return f"{norm_old} -> {norm_path}"
    return None


def _check_content(
    files: list[ChangedFile], paths: list[str], policy: AutoMerge, reasons: list[str]
) -> None:
    deleted_tests: list[str] = []
    binary_hits: list[str] = []
    skip_hits: list[str] = []
    mode_hits: dict[str, list[str]] = {
        "symlink": [],
        "submodule": [],
        "file-mode": [],
        "unknown": [],
    }
    for entry in files:
        norm_path = _normalise_path(entry.path) or entry.path
        deleted = _deleted_test_label(entry, norm_path, policy.test_files)
        if deleted is not None:
            deleted_tests.append(deleted)
        if entry.binary and policy.block_binary:
            binary_hits.append(norm_path)
        if entry.status != "removed" and is_test_file(norm_path, policy.test_files):
            markers = _added_skip_markers(entry.added_lines)
            if markers:
                skip_hits.append(f"{norm_path} ({', '.join(markers)})")
        violation = _mode_violation(entry, norm_path)
        if violation is not None:
            mode_hits[violation[0]].append(violation[1])

    snapshots = [path for path in paths if is_snapshot_file(path)]
    reports = (
        (deleted_tests, "content: deleted test file(s)", ", "),
        (skip_hits, "content: added skip/only marker in test file(s)", "; "),
        (snapshots, "content: changed snapshot file(s)", ", "),
        (binary_hits, "content: binary file change(s)", ", "),
        (mode_hits["symlink"], "content: symlink change(s)", ", "),
        (mode_hits["submodule"], "content: submodule change(s)", ", "),
        (mode_hits["file-mode"], "content: file-mode change(s)", ", "),
        (mode_hits["unknown"], "diff: unreadable file mode for", ", "),
    )
    for items, prefix, sep in reports:
        if items:
            reasons.append(f"{prefix}: {sep.join(sorted(set(items)))}")


def _probe_entry(root: Path, rel: str, kind: str) -> tuple[bool, str | None]:
    """Check whether `root / rel` truly does not exist, or is a readable/traversable `kind`."""
    target = root / rel
    try:
        os.lstat(target)
    except FileNotFoundError:
        return False, None
    except NotADirectoryError as exc:
        return False, f"filesystem: cannot traverse `{rel}` ({exc.strerror or exc})"
    except OSError as exc:
        return False, f"filesystem: cannot access `{rel}` ({exc.strerror or exc})"

    try:
        st = os.stat(target)
    except OSError as exc:
        return False, f"filesystem: cannot access `{rel}` ({exc.strerror or exc})"

    if kind == "dir":
        if not stat.S_ISDIR(st.st_mode):
            return False, f"filesystem: `{rel}` must be a directory"
        try:
            os.listdir(target)
            os.stat(os.path.join(str(target), "."))
        except OSError as exc:
            return False, f"filesystem: cannot read or traverse `{rel}` ({exc.strerror or exc})"
        return True, None

    if not stat.S_ISREG(st.st_mode):
        return False, f"filesystem: `{rel}` must be a regular file"
    try:
        with target.open("rb"):
            pass
    except OSError as exc:
        return False, f"filesystem: cannot read `{rel}` ({exc.strerror or exc})"
    return True, None


def _check_policy_fs(root: Path, reasons: list[str], *, check_bindings: bool = True) -> bool:
    """Refuse when any policy path exists but cannot be accessed, traversed or read.

    Returns False when `.ai/sdlc` itself cannot be traversed or read, so callers skip
    `overlay.load` and `read_installed` (whose `Path.is_dir`/`is_file` calls raise
    `PermissionError` on Python 3.12).
    """

    def record(rel: str, err: str | None) -> None:
        if err is not None and not any(rel in existing for existing in reasons):
            reasons.append(err)

    if check_bindings:
        for binding_file in BINDINGS_FILES:
            _, err = _probe_entry(root, binding_file, "file")
            record(binding_file, err)

    sdlc_ok, sdlc_err = _probe_entry(root, ".ai/sdlc", "dir")
    if sdlc_err is not None:
        record(".ai/sdlc", sdlc_err)
        return False
    if not sdlc_ok:
        return True

    for rel in (overlay.OVERLAY_PATH, INSTALLED_PATH):
        _, err = _probe_entry(root, rel, "file")
        record(rel, err)

    why_ok, why_err = _probe_entry(root, overlay.WHY_DIR, "dir")
    if why_err is not None:
        record(overlay.WHY_DIR, why_err)
        return True
    if not why_ok:
        return True

    try:
        entries = sorted(os.listdir(root / overlay.WHY_DIR))
    except OSError as exc:
        record(
            overlay.WHY_DIR,
            f"filesystem: cannot read `{overlay.WHY_DIR}` ({exc.strerror or exc})",
        )
        return True
    for name in entries:
        if name.endswith(".md"):
            rel = f"{overlay.WHY_DIR}/{name}"
            _, err = _probe_entry(root, rel, "file")
            record(rel, err)
    return True


@dataclass(frozen=True)
class PolicyState:
    """The repo's policy as read once, with the reasons reading it already refuses for."""

    loaded: overlay.Loaded
    reasons: tuple[str, ...]
    sdlc_accessible: bool


def read_policy(root: Path, *, policy_only: bool = False) -> PolicyState:
    """Read the bindings, overlay and why notes, turning anything unreadable into a reason."""
    reasons: list[str] = []
    nested = _nested_policy_root(root)
    if nested is not None:
        reasons.append(
            f"policy root: nested directory `{nested}` is not the git repository root; "
            "diff paths are relative to the repository root"
        )
    sdlc_accessible = _check_policy_fs(root, reasons, check_bindings=not policy_only)
    if not policy_only:
        _check_binding(root, reasons)

    if sdlc_accessible:
        try:
            loaded = overlay.load(root)
        except OSError as exc:
            loaded = overlay.Loaded()
            reasons.append(f"overlay: cannot read `.ai/sdlc` ({exc.strerror or exc})")
    else:
        loaded = overlay.Loaded()
    if loaded.problems:
        first = loaded.problems[0]
        reasons.append(
            f"overlay: {len(loaded.problems)} error(s) in overlay or why notes "
            f"(first: {first.path}: {first.message})"
        )
    return PolicyState(loaded, tuple(reasons), sdlc_accessible)


def evaluate(root: Path, state: PolicyState, check_input: CheckInput) -> dict[str, object]:
    """Run every auto-merge rule and return the JSON verdict payload."""
    reasons = list(state.reasons)
    policy = state.loaded.auto_merge
    tier = _check_tier(check_input.body, policy, reasons)
    _check_title(check_input.title, policy, reasons)

    if check_input.file_count > policy.max_files:
        reasons.append(
            f"size: {check_input.file_count} changed files exceeds max_files ({policy.max_files})"
        )
    if check_input.line_count > policy.max_lines:
        reasons.append(
            f"size: {check_input.line_count} changed lines exceeds max_lines ({policy.max_lines})"
        )

    if check_input.diff_error is not None:
        reasons.append(check_input.diff_error)

    paths = _check_paths(
        root,
        state.loaded,
        check_input.files,
        reasons,
        sdlc_accessible=state.sdlc_accessible,
    )
    _check_content(check_input.files, paths, policy, reasons)

    verdict = "qualifies" if not reasons else "refused"
    return {
        "verdict": verdict,
        "reasons": reasons,
        "tier": tier,
        "size": {"files": check_input.file_count, "lines": check_input.line_count},
        "head": check_input.head,
        "policy": policy.as_json(),
    }


# --- CLI interface, --help and --schema ----------------------------------


CHECK_HELP = """\
Usage:
  sdlc-tools pr auto-merge check <pr> [--policy-only] [--repo <dir>]
  sdlc-tools pr auto-merge check --base <ref> [--title <text>]
      [--body-file <path>] [--policy-only] [--repo <dir>]

Decide whether a pull request qualifies for auto-merge under the repo's
`Auto-merge` binding, `.ai/sdlc/overlay.yaml` policy, built-in never list,
and diff content rules. Read-only: writes nothing and merges nothing.
Unreadable policy data, missing tier or title metadata, too-large or
file-count-mismatched GitHub diffs, and unknown file modes refuse (exit 3).

Arguments:
  <pr>               A GitHub pull request: number, `#N`, `owner/repo#N` or
                     URL. Reads title, body, base, head and diff via `gh`.
  --base <ref>       Local mode: compare `<ref>...HEAD` with `git` instead of
                     reading a pull request through `gh`.
  --title <text>     Pull request title for local mode.
  --body-file <path> File holding the pull request body for local mode.
  --policy-only      Skip rule 1 (the `Auto-merge` binding; unreadable or
                     wrong-type CLAUDE.md/AGENTS.md files do not refuse)
                     and run rules 2 to 7. For a repo that merges through
                     its own tooling and keeps `Auto-merge` `off` or absent.
  --repo <dir>       A path inside the repository whose bindings, overlay and
                     install record apply. Default: the current directory.

Rules (all must pass):
  1  `Auto-merge` binding in CLAUDE.md or AGENTS.md is `on` (skipped with
     `--policy-only`).
  2  `.ai/sdlc/overlay.yaml` and `.ai/sdlc/why/` have no errors.
  3  PR body's `Merge danger & rollback` section states a single tier within
     `auto_merge.ceiling`. `One-way door` never qualifies, and a `Tier:` line
     that names a different tier anywhere after the tier token refuses.
  4  Title starts with a Conventional Commit type not in `blocked_types`, and
     carries no breaking-change `!` unless `block_breaking` is `false`.
  5  Changed files <= `max_files` and added + deleted lines <= `max_lines`.
  6  No changed path matches the built-in never list (`.ai/sdlc/**`, root
     CLAUDE.md, AGENTS.md, VISION.md, CONVENTIONS.md, REVIEW.md,
     `.github/workflows/**`, `.github/actions/**`, and every file in
     `.ai/sdlc/installed.json`), overlay `protected`, `auto_merge.never`,
     contracts or migrations, or a why note's `paths` when that note changes.
  7  No deleted test file, no added skip/only marker in a test file (`.skip`,
     `.only`, `.todo`, `.fails`, `xit(`, `xdescribe(`, `@pytest.mark.skip`,
     `@pytest.mark.xfail`, `pytest.xfail(`, `pytest.importorskip(`,
     `@unittest.skip`, `<id>.Skip(`, `<id>.SkipNow(`, `<id>.Skipf(`), no
     changed snapshot (`**/__snapshots__/**`, `*.snap`),
     no symlink, submodule or file-mode change, and, with `block_binary`
     `true`, no added, edited or deleted binary file (a rename that keeps the
     content passes). Test files are guessed by name (`*.test.*`, `*.spec.*`,
     `test_*.py`, `*_test.py`, `*_test.go`, `*Test.java`, `*Tests.java`,
     `test/`, `tests/`, `__tests__/`), plus the globs in `test_files`.

Output:
  JSON on stdout:
    verdict  `qualifies` or `refused`
    reasons  one string per failed rule; empty when `qualifies`
    tier     `Composes`, `Extends`, `One-way door`, or null when unreadable
    size     {files, lines}: changed files and added + deleted lines
    head     head commit SHA
    policy   resolved `auto_merge` policy with defaults

Exit codes:
  0  Qualifies for auto-merge. JSON printed on stdout.
  1  A `gh` or `git` call failed. Error on stderr.
  2  Wrong call: bad arguments, missing/unreadable `--body-file`, `--repo`
     outside a git repository, or a reference that is not a pull request.
     `error:` and `hint:` on stderr.
  3  Refused by one or more rules. JSON printed on stdout. A caller treats
     every non-zero exit as refused.

Example:
  uv run --project "$T" sdlc-tools pr auto-merge check 7
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

CHECK_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "verdict": {"enum": ["qualifies", "refused"]},
        "reasons": {"type": "array", "items": {"type": "string"}},
        "tier": {"enum": ["Composes", "Extends", "One-way door", None]},
        "size": {
            "type": "object",
            "properties": {
                "files": {"type": "integer", "minimum": 0},
                "lines": {"type": "integer", "minimum": 0},
            },
            "required": ["files", "lines"],
            "additionalProperties": False,
        },
        "head": {"type": "string", "minLength": 1},
        "policy": AUTO_MERGE_SCHEMA,
    },
    "required": ["verdict", "reasons", "tier", "size", "head", "policy"],
    "additionalProperties": False,
}


def _read_body_file(raw: str) -> str:
    path = Path(raw)
    hint = "pass a readable UTF-8 markdown file to --body-file"
    try:
        is_file = path.is_file()
    except OSError as exc:
        raise UsageError(
            f"pr auto-merge check: cannot read --body-file {raw}: {exc}", hint
        ) from exc
    if not is_file:
        raise UsageError(f"pr auto-merge check: --body-file {raw} is not a file", hint)
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise UsageError(
            f"pr auto-merge check: cannot read --body-file {raw}: {exc}", hint
        ) from exc


def _validated_repo(raw: str) -> Path:
    hint = "pass an existing directory inside a git repository to --repo"
    if not raw:
        raise UsageError("pr auto-merge check: --repo must not be empty", hint)
    candidate = Path(raw)
    try:
        is_dir = candidate.is_dir()
        resolved = candidate.resolve() if is_dir else None
    except OSError as exc:
        raise UsageError(
            f"pr auto-merge check: --repo {raw} cannot be accessed: {exc.strerror or exc}", hint
        ) from exc
    if resolved is None:
        raise UsageError(f"pr auto-merge check: --repo {raw} is not a directory", hint)
    if _enclosing_git_root(resolved) is None:
        raise UsageError(f"pr auto-merge check: --repo {raw} is not inside a git repository", hint)
    return resolved


def run_check(args: list[str]) -> int:
    parsed = parse(
        "pr auto-merge check",
        args,
        optional=("pr",),
        options=("--base", "--title", "--body-file", "--repo"),
        flags=("--policy-only",),
    )
    policy_only = "--policy-only" in parsed.flags
    repo = _validated_repo(parsed.options.get("--repo", "."))
    root = _safe_repo_root(repo)
    base = parsed.options.get("--base")
    local_opts = [opt for opt in ("--base", "--title", "--body-file") if opt in parsed.options]
    help_hint = "run `sdlc-tools pr auto-merge check --help` for its arguments"

    if parsed.positionals:
        if local_opts:
            raise UsageError(
                f"pr auto-merge check: cannot combine <pr> with {', '.join(local_opts)}",
                "pass either <pr> or --base <ref> for a local check, not both",
            )
        pull = _safe_parse_ref(parsed.positionals[0], repo, root)
        state = read_policy(root, policy_only=policy_only)
        check_input = read_pr_input(pull)
    else:
        if base is None:
            raise UsageError("pr auto-merge check needs <pr> or --base <ref>", help_hint)
        if not base or base.startswith("-"):
            raise UsageError(
                f"pr auto-merge check: --base takes a git ref, got `{base}`",
                "pass the base branch, such as --base origin/main",
            )
        title = parsed.options.get("--title", "")
        body = (
            _read_body_file(parsed.options["--body-file"])
            if "--body-file" in parsed.options
            else ""
        )
        state = read_policy(root, policy_only=policy_only)
        check_input = read_local_input(root, base, title, body, state.loaded.auto_merge.test_files)

    result = evaluate(root, state, check_input)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["verdict"] == "qualifies" else 3
