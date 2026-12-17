"""`sdlc-tools pr auto-merge ready`: can GitHub auto-merge into this branch at all?

Three reads, each `pass`, `fail` or `unknown`: the repository allows
auto-merge, it allows squash merging (`pr-checks` arms with `--squash`), and
the branch requires the `Automated Code Review` status check. A read that
fails is `unknown`, never `pass`, so a caller never arms on an unverified
answer.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

from . import jsontext
from .cliargs import parse
from .errors import UsageError
from .github import gh_try

REQUIRED_CHECK = "Automated Code Review"
_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_EMPTY_PROTECTION = ("Branch not protected", "Required status checks not enabled")
_HTTP_404 = "(HTTP 404)"

_SETTINGS_QUERY = (
    "query($owner:String!,$name:String!){repository(owner:$owner,name:$name)"
    "{autoMergeAllowed squashMergeAllowed}}"
)
_RULES_JQ = (
    '.[] | select(.type == "required_status_checks")'
    " | .parameters?.required_status_checks[]?.context"
)
_PROTECTION_JQ = "(.contexts // [])[], (.checks // [])[]?.context"

_SETTINGS = {
    "autoMergeAllowed": (
        "Allow auto-merge",
        (
            "Turn on Allow auto-merge in the repository's Settings → General → Pull Requests "
            "(needs a repository admin)"
        ),
    ),
    "squashMergeAllowed": (
        "Allow squash merging",
        (
            "Turn on Allow squash merging in the repository's Settings → General → Pull Requests "
            "(needs a repository admin)"
        ),
    ),
}


def _check(name: str, state: str, detail: str, fix: str | None = None) -> dict[str, object]:
    return {"name": name, "state": state, "detail": detail, "fix": fix if state == "fail" else None}


def _error(result: Any) -> str:
    return (result.stderr or result.stdout or "").strip() or f"gh exited {result.returncode}"


def _settings_checks(owner: str, name: str) -> list[dict[str, object]]:
    result = gh_try(
        "api",
        "graphql",
        "-f",
        f"query={_SETTINGS_QUERY}",
        "-f",
        f"owner={owner}",
        "-f",
        f"name={name}",
    )
    repository: Any = None
    problem: str | None = None
    if result.returncode != 0:
        problem = f"gh api graphql failed: {_error(result)}"
    else:
        try:
            data = jsontext.loads(result.stdout)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            problem = "gh api graphql printed no JSON object"
        elif data.get("errors"):
            first = data["errors"][0] if isinstance(data["errors"], list) else data["errors"]
            message = first.get("message", first) if isinstance(first, dict) else first
            problem = f"gh api graphql failed: {message}"
        else:
            repository = (data.get("data") or {}).get("repository")
            if not isinstance(repository, dict):
                problem = "GraphQL returned no repository"
    checks = []
    for field, (label, fix) in _SETTINGS.items():
        if problem is not None:
            checks.append(_check(field, "unknown", problem))
            continue
        value = repository.get(field)
        if value is True:
            checks.append(_check(field, "pass", f"{label} is on"))
        elif value is False:
            checks.append(_check(field, "fail", f"{label} is off", fix))
        else:
            checks.append(
                _check(field, "unknown", f"GraphQL `{field}` is {json.dumps(value)}, not a boolean")
            )
    return checks


def _contexts(stdout: str) -> set[str]:
    return {line.strip() for line in stdout.splitlines() if line.strip()}


def _required_check(slug: str, branch: str) -> dict[str, object]:
    encoded = quote(branch, safe="")
    rules = gh_try("api", "--paginate", f"repos/{slug}/rules/branches/{encoded}", "--jq", _RULES_JQ)
    protection = gh_try(
        "api",
        f"repos/{slug}/branches/{encoded}/protection/required_status_checks",
        "--jq",
        _PROTECTION_JQ,
    )
    sources: dict[str, str] = {}
    found = False
    problems: list[str] = []

    if rules.returncode == 0:
        found = found or REQUIRED_CHECK in _contexts(rules.stdout)
        sources["rules"] = "read"
    elif _HTTP_404 in _error(rules):
        sources["rules"] = "404"
    else:
        problems.append(f"branch rules: {_error(rules)}")

    protection_error = _error(protection)
    if protection.returncode == 0:
        found = found or REQUIRED_CHECK in _contexts(protection.stdout)
        sources["protection"] = "read"
    elif _HTTP_404 in protection_error and any(m in protection_error for m in _EMPTY_PROTECTION):
        sources["protection"] = "none"
    else:
        problems.append(f"classic branch protection: {protection_error}")

    if found:
        return _check("requiredCheck", "pass", f"`{branch}` requires `{REQUIRED_CHECK}`")
    if sources.get("rules") == "404" and sources.get("protection") == "none":
        problems.append("branch rules: 404 on both sources")
    if problems:
        return _check(
            "requiredCheck",
            "unknown",
            f"could not confirm `{branch}` requires `{REQUIRED_CHECK}`: " + "; ".join(problems),
        )
    return _check(
        "requiredCheck",
        "fail",
        f"`{branch}` does not require `{REQUIRED_CHECK}`",
        f"Require the `{REQUIRED_CHECK}` status check on `{branch}` in a ruleset or branch "
        "protection (needs a repository admin)",
    )


def ready(owner: str, name: str, branch: str) -> dict[str, object]:
    slug = f"{owner}/{name}"
    checks = [*_settings_checks(owner, name), _required_check(slug, branch)]
    states = {check["state"] for check in checks}
    verdict = "no" if "fail" in states else "unknown" if "unknown" in states else "yes"
    return {"repo": slug, "branch": branch, "ready": verdict, "checks": checks}


HELP = f"""\
Usage:
  sdlc-tools pr auto-merge ready <owner/repo> <branch>

Read whether GitHub can auto-merge a pull request into <branch> the way
`pr-checks` arms it. Three checks, each `pass`, `fail` or `unknown`:

  autoMergeAllowed    the repository allows auto-merge (GraphQL)
  squashMergeAllowed  the repository allows squash merging (GraphQL);
                      `pr-checks` arms with `--squash`
  requiredCheck       <branch> requires the `{REQUIRED_CHECK}` status
                      check, in an active ruleset (`rules/branches`) or classic
                      branch protection (`protection/required_status_checks`)

GraphQL answers both settings to a token with read access; the REST
repository endpoint answers them only to an admin. A read that fails, or a
setting that is not a boolean, is `unknown`. For `requiredCheck`, a 404
`Branch not protected` or `Required status checks not enabled` on classic
protection means that source requires nothing; any other failure, a generic
404 `Not Found` included, or a 404 from both sources, is `unknown` unless
the other source lists the check.

Arguments:
  <owner/repo>  The GitHub repository, such as `acme/shop`.
  <branch>      The branch pull requests merge into. URL-encoded for you.

Output:
  JSON on stdout:
    repo, branch  As given
    ready         `no` when any check fails, else `unknown` when any check is
                  unknown, else `yes`
    checks        One object per check: name, state, detail, and fix (what a
                  human changes to make a failing check pass; null otherwise)

Exit codes:
  0  Printed, whatever the verdict. A failed read is an `unknown` check.
  1  `gh` is not installed.
  2  Wrong call: a missing argument, or an <owner/repo> or <branch> that is
     not one.

Example:
  uv run --project "$T" sdlc-tools pr auto-merge ready acme/shop main
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

_STATE = {"enum": ["pass", "fail", "unknown"]}

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "repo": {"type": "string"},
        "branch": {"type": "string"},
        "ready": {"enum": ["yes", "no", "unknown"]},
        "checks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"enum": ["autoMergeAllowed", "squashMergeAllowed", "requiredCheck"]},
                    "state": _STATE,
                    "detail": {"type": "string"},
                    "fix": {"type": ["string", "null"]},
                },
                "required": ["name", "state", "detail", "fix"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["repo", "branch", "ready", "checks"],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    parsed = parse("pr auto-merge ready", args, required=("owner/repo", "branch"))
    slug, branch = parsed.positionals
    parts = slug.split("/")
    hint = "run `sdlc-tools pr auto-merge ready --help` for its arguments"
    if len(parts) != 2 or not all(_NAME.match(p) and p not in (".", "..") for p in parts):
        raise UsageError(f"pr auto-merge ready: {slug!r} is not an <owner/repo>", hint)
    if not branch.strip():
        raise UsageError("pr auto-merge ready: <branch> is blank", hint)
    print(json.dumps(ready(parts[0], parts[1], branch), indent=2, ensure_ascii=False))
    return 0
