"""`sdlc-tools tracker resolve`: which tracker holds a ticket, with no network call.

Also the guard every GitHub-only command runs first: a Jira reference, or any
reference that would stop for the human, exits 2.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .bindings import read_bindings, repo_root
from .cliargs import parse
from .errors import UsageError

GITHUB_SKILL = "manage-github-issue"
GITHUB_HOSTS = frozenset({"github.com", "www.github.com"})
JIRA_SKILL = "manage-jira-ticket"

_KEY = re.compile(r"^([A-Z][A-Z0-9_]*)-(\d+)$")
_NUMBER = re.compile(r"^#?(\d+)$")
_SLUG_REF = re.compile(r"^([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)#(\d+)$")
_GITHUB_ISSUE = re.compile(r"^/([^/]+)/([^/]+)/issues/(\d+)/?$")
_JIRA_ROW = re.compile(
    r"^Jira,\s*project keys?\s+(?P<keys>.+?),\s*site\s+`?(?P<site>[A-Za-z0-9.-]+)`?\s*$",
    re.IGNORECASE,
)
_ORIGIN = re.compile(
    r"^(?:git@github\.com:|ssh://git@github\.com/|https://(?:[^@/]+@)?github\.com/)"
    r"(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$"
)


@dataclass(frozen=True)
class TrackerRow:
    kind: str  # "github" or "jira"
    keys: tuple[str, ...] = ()
    site: str | None = None


@dataclass(frozen=True)
class GitHubIssue:
    owner: str
    repo: str
    number: int

    @property
    def ref(self) -> str:
        return f"{self.owner}/{self.repo}#{self.number}"

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.repo}"


def parse_tracker_row(value: str) -> TrackerRow | None:
    """The accepted `Issue tracker` values, as setup's bindings reference lists them."""
    text = value.strip().strip("`").strip()
    if re.fullmatch(r"GitHub(?: Issues)?", text, re.IGNORECASE):
        return TrackerRow(kind="github")
    match = _JIRA_ROW.match(text)
    if not match:
        return None
    keys = re.split(
        r"\s*,\s*|\s+and\s+", match.group("keys").replace("`", "").strip(), flags=re.IGNORECASE
    )
    if not keys or not all(re.fullmatch(r"[A-Z][A-Z0-9_]*", key) for key in keys):
        return None
    return TrackerRow(kind="jira", keys=tuple(keys), site=match.group("site").lower())


def _found(tracker: str, ref: str) -> dict[str, object]:
    skill = GITHUB_SKILL if tracker == "github" else JIRA_SKILL
    return {"tracker": tracker, "ref": ref, "skill": skill, "stop": None}


def _stop(kind: str, message: str) -> dict[str, object]:
    return {"tracker": None, "ref": None, "skill": None, "stop": {"kind": kind, "message": message}}


def _keys_text(keys: tuple[str, ...]) -> str:
    quoted = [f"`{key}`" for key in keys]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]


def _jira_url_key(url: str) -> tuple[str, str] | None:
    """(host, key) for a Jira issue URL, or None."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    match = re.search(r"/browse/([A-Z][A-Z0-9_]*-\d+)", parsed.path)
    key = match.group(1) if match else None
    if key is None:
        selected = parse_qs(parsed.query).get("selectedIssue", [])
        key = selected[0] if selected and _KEY.match(selected[0]) else None
    return (parsed.hostname.lower(), key) if key else None


def origin_slug(origin: str | None) -> tuple[str, str] | None:
    match = _ORIGIN.match(origin.strip()) if origin else None
    return (match.group("owner"), match.group("repo")) if match else None


def _check_jira_key(key: str, row: TrackerRow) -> dict[str, object]:
    prefix = _KEY.match(key).group(1)  # type: ignore[union-attr]
    if prefix in row.keys:
        return _found("jira", key)
    noun = "project" if len(row.keys) == 1 else "projects"
    return _stop(
        "ask",
        f"The bindings name {noun} {_keys_text(row.keys)}, and this argument is `{key}`. "
        f"Confirm it, or add `{prefix}` to the `Issue tracker` row.",
    )


def resolve(ref: str, row: TrackerRow, origin: str | None) -> dict[str, object]:
    ref = ref.strip()
    parsed = urlparse(ref)
    if parsed.scheme in ("http", "https") and parsed.hostname:
        host = parsed.hostname.lower()
        if host in GITHUB_HOSTS:
            match = _GITHUB_ISSUE.match(parsed.path)
            if not match:
                raise UsageError(
                    f"not a GitHub issue URL: {ref}",
                    "pass https://github.com/<owner>/<repo>/issues/<N>",
                )
            return _found("github", f"{match.group(1)}/{match.group(2)}#{match.group(3)}")
        jira = _jira_url_key(ref)
        if jira is None:
            raise UsageError(
                f"not a ticket URL: {ref}",
                "pass a GitHub issue URL, a Jira issue URL, a Jira key or an issue number",
            )
        url_host, key = jira
        if row.kind != "jira":
            return _stop(
                "ask",
                f"The bindings track issues on GitHub, and this argument is the Jira URL {ref}. "
                "Which ticket is it: a GitHub issue URL or number, or should the "
                "`Issue tracker` row name Jira?",
            )
        if url_host != row.site:
            return _stop(
                "hard",
                f"{ref} is on {url_host}, and the bindings record the Jira site {row.site}. "
                "This is another company's Jira: nothing is read from it.",
            )
        return _check_jira_key(key, row)
    slug_ref = _SLUG_REF.match(ref)
    if slug_ref:
        return _found("github", ref)
    if _KEY.match(ref):
        if row.kind != "jira":
            return _stop(
                "ask",
                f"The bindings track issues on GitHub, and this argument is the Jira key `{ref}`. "
                "Which ticket is it: a GitHub issue URL or number, or should the "
                "`Issue tracker` row name Jira?",
            )
        return _check_jira_key(ref, row)
    number = _NUMBER.match(ref)
    if number:
        if row.kind == "jira":
            return _stop(
                "ask",
                f"The bindings track issues in Jira, and `{ref}` is a bare number. "
                "Which ticket is it: a Jira key or a GitHub issue URL?",
            )
        slug = origin_slug(origin)
        if slug is None:
            return _stop(
                "ask",
                f"`{ref}` is an issue number, and this checkout's `origin` remote is not on "
                "GitHub. Which issue is it? Pass its full GitHub URL.",
            )
        return _found("github", f"{slug[0]}/{slug[1]}#{number.group(1)}")
    raise UsageError(
        f"not a ticket reference: {ref}",
        "pass a GitHub issue URL, a Jira issue URL, a Jira key such as GA-240, or an issue number",
    )


def _origin_url(repo: Path) -> str | None:
    # The configured URL, before any `insteadOf` rewrite: the GitHub identity.
    result = subprocess.run(
        ["git", "config", "--get", "remote.origin.url"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def resolve_in(ref: str, repo: Path) -> dict[str, object]:
    """Resolve `ref` against the bindings and origin of the repository holding `repo`."""
    root = repo_root(repo)
    bindings = read_bindings(root)
    value = bindings.value("Issue tracker")
    if value is None:
        row: TrackerRow | None = TrackerRow(kind="github")
    else:
        row = parse_tracker_row(value)
    if row is None:
        return _stop(
            "ask",
            f"The `Issue tracker` row in {bindings.file} reads `{value}`, which names no "
            "tracker this tool reads: `GitHub Issues`, or `Jira, project key <KEY>, site "
            "<site>`. Answer it, or rerun `setup` to record it.",
        )
    return resolve(ref, row, _origin_url(root))


def jira_read_hint(key: str) -> str:
    """The hint for a Jira ticket a GitHub-only read refuses: the MCP read to make."""
    return (
        "read it with the Jira MCP tool, as manage-jira-ticket's "
        '"Read the ticket" says:\n'
        f'      jira_get_issue(issueKey: "{key}", detail: "full", comments: "all")'
    )


def github_issue(
    ref: str, repo: Path, command: str, jira_hint: Callable[[str], str] = jira_read_hint
) -> GitHubIssue:
    """The guard a GitHub-only command runs first. Raises `UsageError` (exit 2).

    A Jira reference gets `jira_hint(key)`, the Jira MCP call to make instead,
    only once the tracker rules accept it: a URL on another site is a hard
    stop, and a key the row does not record, or any Jira reference under a
    GitHub tracker, is the question `tracker resolve` asks.
    """
    key = ref.strip()
    result = resolve_in(ref, repo)
    stop = result["stop"]
    jira_key = None
    if result["tracker"] == "jira":
        jira_key = str(result["ref"])
    elif _KEY.match(key):
        jira_key = key
    elif (urlparse(key).hostname or "").lower() not in GITHUB_HOSTS:
        jira = _jira_url_key(key)
        jira_key = jira[1] if jira else None
    if jira_key is not None:
        if stop is not None and stop["kind"] == "hard":  # type: ignore[index]
            raise UsageError(
                str(stop["message"]),  # type: ignore[index]
                "ask the human for a ticket on this repo's own tracker",
            )
        message = f"{command} supports GitHub issues only. {jira_key} is a Jira key."
        if result["tracker"] == "jira":
            raise UsageError(message, jira_hint(jira_key))
        raise UsageError(message, str(stop["message"]))  # type: ignore[index]
    if stop is not None:
        raise UsageError(
            str(stop["message"]),  # type: ignore[index]
            "settle the reference with `sdlc-tools tracker resolve` first, "
            "then pass a GitHub issue URL",
        )
    owner_repo, number = str(result["ref"]).split("#")
    owner, name = owner_repo.split("/")
    return GitHubIssue(owner=owner, repo=name, number=int(number))


RESOLVE_HELP = """\
Usage:
  sdlc-tools tracker resolve <ref> [--repo <dir>]

Decide which tracker holds a ticket, from the reference and the bindings'
`Issue tracker` row, with no network call.

Arguments:
  <ref>         A GitHub issue URL, owner/repo#N, an issue number (`123`
                or `#123`), a Jira key (`GA-240`) or a Jira issue URL
                (`https://<site>/browse/GA-240`).
  --repo <dir>  A path inside the repository whose bindings and `origin`
                apply. Default: the current directory.

Rules:
  A GitHub issue URL, or owner/repo#N, stays on GitHub under any tracker.
  A bare number is this repo's issue under GitHub, owner/repo read from
  the `origin` remote URL, and a question under Jira. A Jira key or URL is
  a question under GitHub. Under Jira, a URL on another site is a hard
  stop, and a key whose prefix the row does not record is a question. An
  absent row reads as GitHub. A row this tool cannot read is a question
  naming `setup`.

Output:
  JSON on stdout:
    tracker  "github" or "jira"; null on a stop
    ref      owner/repo#N or KEY-N; null on a stop
    skill    manage-github-issue or manage-jira-ticket; null on a stop
    stop     null, or {kind, message}: kind "ask" is a question for the
             human, kind "hard" ends the run with no appeal

Exit codes:
  0  Printed. A stop is part of the result.
  1  Not used: a repository with no `origin` reads as no origin.
  2  Wrong call: <ref> is not a ticket reference of any shape.

Example:
  uv run --project "$T" sdlc-tools tracker resolve 12 --repo .
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

_NULLABLE = {"type": ["string", "null"]}
RESOLVE_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "tracker": {"enum": ["github", "jira", None]},
        "ref": _NULLABLE,
        "skill": {"enum": [GITHUB_SKILL, JIRA_SKILL, None]},
        "stop": {
            "oneOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "properties": {
                        "kind": {"enum": ["ask", "hard"]},
                        "message": {"type": "string"},
                    },
                    "required": ["kind", "message"],
                    "additionalProperties": False,
                },
            ]
        },
    },
    "required": ["tracker", "ref", "skill", "stop"],
    "additionalProperties": False,
}


def run_resolve(args: list[str]) -> int:
    parsed = parse("tracker resolve", args, required=("ref",), options=("--repo",))
    repo = Path(parsed.options.get("--repo", ".")).resolve()
    print(json.dumps(resolve_in(parsed.positionals[0], repo), indent=2))
    return 0
