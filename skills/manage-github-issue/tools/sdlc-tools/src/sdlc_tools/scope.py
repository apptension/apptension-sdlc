"""`sdlc-tools scope hash|marker`: the body hash and the newest Scope refined comment.

GitHub issues are read through gh. A Jira ticket is read from a saved
`jira_get_issue` response, since the Jira token stays in the MCP server.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import jsontext
from .cliargs import parse
from .errors import UsageError
from .github import gh_json
from .labels import UNKNOWN_TIME, Comment, collect_handoff, has_label, label_line, newest, when
from .tracker import github_issue

_MARKER = re.compile(r"·\s*(\d{4}-\d{2}-\d{2})\s*·\s*body\s+([0-9a-f]{12})\b")
_AGENT_LABELS = ("Scope refined", "Agent context", "Plan handoff")
_INVOCATION = 'uv run --project "$T" sdlc-tools'
_T_LINE = "  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.\n"
_JIRA_CALL = 'jira_get_issue(issueKey: "<KEY>", detail: "full", comments: "all")'


def body_hash(body: str) -> str:
    """The first 12 hex digits of SHA-256 of the body, carriage returns removed, nothing added."""
    return hashlib.sha256(body.replace("\r", "").encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True)
class Ticket:
    ref: str
    body: str
    comments: list[Comment]
    authors: dict[str, str | None]  # comment reference → author


# --- reading ------------------------------------------------------------------


def _unwrap_jira(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict) and isinstance(raw.get("content"), list):
        texts = [part.get("text") for part in raw["content"] if isinstance(part, dict)]
        text = next((t for t in texts if isinstance(t, str)), None)
        if text is not None:
            raw = jsontext.loads(text)
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        raw = raw["data"]
    if isinstance(raw, dict) and isinstance(raw.get("fields"), dict) and "description" not in raw:
        raw = {**raw, **raw["fields"]}
    if not isinstance(raw, dict) or "key" not in raw:
        raise ValueError("no issue key")
    return raw


def _jira_comment(
    entry: dict[str, Any], key: str, path: Path, hint: str
) -> tuple[Comment, str | None]:
    """One saved Jira comment and its author's name. `UsageError` on a field of the wrong type."""
    if entry.get("bodyClipped"):
        raise UsageError(
            f"comment {entry.get('id')} in {path} is clipped, so its label cannot be read",
            f'read the ticket again with comments: "all" and save that response: {_JIRA_CALL}',
        )
    ref = f"{key} comment {entry.get('id')}"
    body, created, author = entry.get("body"), entry.get("created"), entry.get("author")
    if isinstance(author, dict):
        author = author.get("displayName")
    if not isinstance(body, str | None):
        raise UsageError(f"{path}: {ref} has a `body` that is not text", hint)
    # The newest marker is found by `created`, so a comment without one cannot be placed.
    if not isinstance(created, str) or not created.strip():
        raise UsageError(f"{path}: {ref} has no `created` time", hint)
    if when(created) == UNKNOWN_TIME:
        raise UsageError(f"{path}: {ref} has a `created` time it cannot read: {created}", hint)
    if not isinstance(author, str | None):
        raise UsageError(f"{path}: {ref} has an `author` that is not a name", hint)
    return Comment(body or "", created, ref), author


def jira_ticket(path: Path) -> Ticket:
    hint = f"save the full response of {_JIRA_CALL} to the file, exactly as returned"
    try:
        raw = _unwrap_jira(jsontext.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise UsageError(f"{path} is not a saved jira_get_issue response: {exc}", hint) from exc
    key = raw["key"]
    if not isinstance(key, str) or not key.strip():
        raise UsageError(f"{path}: `key` is not a Jira issue key", hint)
    entries = raw.get("comments")
    if entries is None and isinstance(raw.get("comment"), dict):
        entries = raw["comment"].get("comments")
    description = raw.get("description")
    if not isinstance(entries, list | None) or not all(isinstance(e, dict) for e in entries or []):
        raise UsageError(f"{path}: `comments` is not a list of comment objects", hint)
    if not isinstance(description, str | None):
        raise UsageError(f"{path}: `description` is not markdown text", hint)
    comments: list[Comment] = []
    authors: dict[str, str | None] = {}
    for entry in entries or []:
        comment, author = _jira_comment(entry, key, path, hint)
        authors[comment.url] = author
        comments.append(comment)
    return Ticket(key, description or "", comments, authors)


def _github_ticket(ref: str, repo: Path, command: str) -> Ticket:
    issue = github_issue(ref, repo, command)
    data = gh_json(
        "issue", "view", str(issue.number), "--repo", issue.slug, "--json", "body,comments"
    )
    comments: list[Comment] = []
    authors: dict[str, str | None] = {}
    for entry in data.get("comments") or []:
        url = entry.get("url") or ""
        authors[url] = (entry.get("author") or {}).get("login")
        comments.append(Comment(entry.get("body") or "", entry.get("createdAt") or "", url))
    return Ticket(issue.ref, data.get("body") or "", comments, authors)


def load(command: str, args: list[str]) -> Ticket:
    parsed = parse(command, args, optional=("ref",), options=("--repo", "--from-file"))
    if "--from-file" in parsed.options:
        return jira_ticket(Path(parsed.options["--from-file"]))
    if not parsed.positionals:
        raise UsageError(
            f"{command} needs <ref> or --from-file <file>",
            f"run `sdlc-tools {command} --help` for its arguments",
        )
    ref = parsed.positionals[0]
    repo = Path(parsed.options.get("--repo", ".")).resolve()
    try:
        return _github_ticket(ref, repo, command)
    except UsageError as exc:
        key = re.search(r"(\S+) is a Jira key", exc.message)
        if key is None or "jira_get_issue" not in exc.hint:
            raise
        call = _JIRA_CALL.replace("<KEY>", key.group(1))
        raise UsageError(
            exc.message.replace("supports GitHub issues only", "reads GitHub through gh"),
            f"read the ticket with {call}, save the response to a file, "
            "and pass --from-file <file>",
        ) from exc


# --- the commands ---------------------------------------------------------------


def hash_result(ticket: Ticket) -> dict[str, str]:
    return {"ref": ticket.ref, "hash": body_hash(ticket.body)}


def marker_result(ticket: Ticket) -> dict[str, Any]:
    current = body_hash(ticket.body)
    found = newest(ticket.comments, "Scope refined")
    marker = None
    newer: list[dict[str, Any]] = []
    if found is not None:
        match = _MARKER.search(label_line(found.body))
        marker = {
            "comment": found.url,
            "createdAt": found.created_at,
            "date": match.group(1) if match else None,
            "hash": match.group(2) if match else None,
        }
        newer = [
            {"author": ticket.authors.get(c.url), "createdAt": c.created_at, "comment": c.url}
            for c in sorted(ticket.comments, key=lambda c: when(c.created_at))
            if when(c.created_at) > when(found.created_at)
            and not any(has_label(c.body, label) for label in _AGENT_LABELS)
        ]
    handoff = collect_handoff(ticket.comments)
    stale = None
    if handoff is not None:
        stale = found is not None and when(found.created_at) > when(handoff.created_at)
    return {
        "ref": ticket.ref,
        "bodyHash": current,
        "marker": marker,
        "matches": None if marker is None else marker["hash"] == current,
        "newerComments": newer,
        "handoff": None
        if handoff is None
        else {"comment": handoff.url, "createdAt": handoff.created_at},
        "handoffStale": stale,
    }


_ARGS = """\
Arguments:
  <ref>              A GitHub issue URL, owner/repo#N, or an issue
                     number. Omit it with --from-file.
  --from-file <file> A Jira ticket: the saved response of
                     jira_get_issue(issueKey: "<KEY>", detail: "full",
                     comments: "all"), exactly as returned.
  --repo <dir>       A path inside the repository whose bindings and
                     `origin` apply. Default: the current directory.

The body hash is the first 12 hex digits of the SHA-256 of the body as the
tracker returns it, with every carriage return removed and no newline added:
`tr -d '\\r' | sha256sum | cut -c1-12`."""

_REFUSES = """\
Refuses:
  A Jira key or URL without --from-file, with exit 2. When the `Issue
  tracker` row accepts it, the hint says to read the ticket with
  jira_get_issue(issueKey: "<KEY>", detail: "full", comments: "all"), save
  the response, and pass --from-file. Otherwise the hint is `tracker
  resolve`'s question, or a hard stop for another Jira site. A response
  with a clipped comment, with exit 2: read it again with comments: "all"."""

HASH_HELP = f"""\
Usage:
  sdlc-tools scope hash <ref> [--repo <dir>]
  sdlc-tools scope hash --from-file <file>

Hash a ticket's body, as a Scope refined comment records it.

{_ARGS}

Output:
  JSON on stdout:
    ref   owner/repo#N, or the Jira key
    hash  the body hash: 12 lowercase hex digits

Exit codes:
  0  Printed.
  1  The gh call failed. The gh error is on stderr.
  2  Wrong call: a Jira <ref> without --from-file, or a file that is not a
     saved jira_get_issue response.

{_REFUSES}

Example:
  {_INVOCATION} scope hash 12
{_T_LINE}"""

MARKER_HELP = f"""\
Usage:
  sdlc-tools scope marker <ref> [--repo <dir>]
  sdlc-tools scope marker --from-file <file>

Find the newest Scope refined comment, compare its hash with the body, list
the comments after it, and judge the Plan handoff's freshness.

{_ARGS}

The newest marker is the comment created last whose label line carries
**Scope refined**, whoever wrote it. The label line is the first line, or
the first after a leading `> [!NOTE]` note, and a marker such as Jira's
`:claude:` may come before the label. Creation times decide, never the date
in the label.

Output:
  JSON on stdout:
    ref            owner/repo#N, or the Jira key
    bodyHash       the current body hash
    marker         null, or {{comment, createdAt, date, hash}}: comment is the
                   URL on GitHub, `<KEY> comment <id>` on Jira; date and hash
                   are read from the label line, null when it lacks them
    matches        true when marker.hash equals bodyHash; null with no marker
    newerComments  the comments created after the marker, oldest first,
                   leaving out Scope refined, Agent context and Plan handoff
                   comments: {{author, createdAt, comment}}
    handoff        null, or the newest Plan handoff: {{comment, createdAt}},
                   part 1's for a split one
    handoffStale   true when the marker was created after the handoff;
                   false when not, or with no marker; null with no handoff

Exit codes:
  0  Printed.
  1  The gh call failed. The gh error is on stderr.
  2  Wrong call: a Jira <ref> without --from-file, or a file that is not a
     saved jira_get_issue response.

{_REFUSES}

Example:
  {_INVOCATION} scope marker 12
{_T_LINE}"""

_NULL_STR = {"type": ["string", "null"]}
HASH_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "ref": {"type": "string"},
        "hash": {"type": "string", "pattern": "^[0-9a-f]{12}$"},
    },
    "required": ["ref", "hash"],
    "additionalProperties": False,
}
_COMMENT_REF = {
    "type": "object",
    "properties": {"comment": {"type": "string"}, "createdAt": {"type": "string"}},
    "required": ["comment", "createdAt"],
    "additionalProperties": False,
}
MARKER_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "ref": {"type": "string"},
        "bodyHash": {"type": "string", "pattern": "^[0-9a-f]{12}$"},
        "marker": {
            "oneOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "properties": {
                        "comment": {"type": "string"},
                        "createdAt": {"type": "string"},
                        "date": _NULL_STR,
                        "hash": _NULL_STR,
                    },
                    "required": ["comment", "createdAt", "date", "hash"],
                    "additionalProperties": False,
                },
            ]
        },
        "matches": {"type": ["boolean", "null"]},
        "newerComments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "author": _NULL_STR,
                    "createdAt": {"type": "string"},
                    "comment": {"type": "string"},
                },
                "required": ["author", "createdAt", "comment"],
                "additionalProperties": False,
            },
        },
        "handoff": {"oneOf": [{"type": "null"}, _COMMENT_REF]},
        "handoffStale": {"type": ["boolean", "null"]},
    },
    "required": [
        "ref",
        "bodyHash",
        "marker",
        "matches",
        "newerComments",
        "handoff",
        "handoffStale",
    ],
    "additionalProperties": False,
}


def run_hash(args: list[str]) -> int:
    print(json.dumps(hash_result(load("scope hash", args)), indent=2))
    return 0


def run_marker(args: list[str]) -> int:
    print(json.dumps(marker_result(load("scope marker", args)), indent=2))
    return 0
