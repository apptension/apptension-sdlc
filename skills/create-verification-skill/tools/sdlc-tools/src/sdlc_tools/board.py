"""`sdlc-tools board move`: move a GitHub issue's card on the bindings' `Board` project.

A stage is a slug, such as `in-progress`. `option_name` turns it into the
Status option to look for, so a project whose columns carry other names
needs a change there alone.
"""

from __future__ import annotations

import datetime
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import jsontext
from .bindings import Bindings, read_bindings, repo_root
from .cliargs import parse
from .errors import UsageError
from .github import gh_try, json_type
from .tracker import GitHubIssue, github_issue

# Each stage's slug, and the Status option it matches by default.
STAGES: dict[str, str] = {
    "in-progress": "In progress",
    "in-review": "In review",
    "ready": "Ready",
    "backlog": "Backlog",
}
# The stage whose move also puts the card in the current iteration.
ITERATION_STAGE = "in-progress"

_BOARD_OWNER = re.compile(r"\b(?:org|organization|user)\s+`?([A-Za-z0-9-]+)`?", re.IGNORECASE)
_BOARD_NUMBER = re.compile(r"project\s+#(\d+)", re.IGNORECASE)


def board_project(bindings: Bindings) -> tuple[str, int] | None:
    """(owner, number) of the project the `Board` row names, or None."""
    value = bindings.value("Board")
    if not value:
        return None
    owner = _BOARD_OWNER.search(value)
    number = _BOARD_NUMBER.search(value)
    return (owner.group(1), int(number.group(1))) if owner and number else None


def option_name(slug: str, bindings: Bindings) -> str:
    """The Status option name a stage moves the card to.

    The default name for now. A per-repo mapping, read from `bindings`, goes
    here.
    """
    del bindings
    return STAGES[slug]


def today() -> datetime.date:
    """Today's date in the host's local time zone."""
    return datetime.datetime.now().astimezone().date()


def _jira_transition_hint(key: str) -> str:
    return (
        "move it with the Jira MCP tool, as manage-jira-ticket's "
        '"Move the ticket" says:\n'
        f'      jira_transition(issueKey: "{key}", transition: "<the recorded status>")'
    )


@dataclass
class _Result:
    issue: GitHubIssue
    stage: str
    project: str | None = None
    moved: bool = False
    item_id: str | None = None
    status: str | None = None
    iteration_action: str = "none"
    iteration_title: str | None = None
    say: list[str] = field(default_factory=list)

    def as_json(self) -> dict[str, Any]:
        return {
            "ref": self.issue.ref,
            "stage": self.stage,
            "project": self.project,
            "moved": self.moved,
            "itemId": self.item_id,
            "status": self.status,
            "iteration": {"action": self.iteration_action, "title": self.iteration_title},
            "say": self.say,
        }


class _Skip(Exception):
    """A failed step: the result carries its line, and the move stops there."""


def _error(args: tuple[str, ...], result: Any) -> str:
    detail = (result.stderr or result.stdout).strip()
    return f"gh {' '.join(args[:2])} failed: {detail}"


def _gh_json(*args: str) -> tuple[dict[str, Any] | None, str | None]:
    """gh's JSON object and None, or None and the gh error or the malformed output."""
    result = gh_try(*args)
    if result.returncode != 0:
        return None, _error(args, result)
    try:
        data = jsontext.loads(result.stdout)
    except ValueError:  # JSONDecodeError, or a number past the digit limit
        return None, f"gh {' '.join(args[:2])} printed no JSON: {result.stdout[:200]}"
    if not isinstance(data, dict):
        return None, (
            f"gh {' '.join(args[:2])} printed {json_type(data)} where a JSON object was expected"
        )
    return data, None


def _gh_ok(*args: str) -> str | None:
    result = gh_try(*args)
    return None if result.returncode == 0 else _error(args, result)


def _graphql(query: str, **variables: str) -> tuple[Any, str | None]:
    args = ["api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        args += ["-f", f"{name}={value}"]
    data, error = _gh_json(*args)
    if error is not None or data is None:
        return None, error
    if data.get("errors"):
        return None, f"gh api graphql failed: {data['errors'][0].get('message', data['errors'])}"
    if not isinstance(data.get("data"), dict):
        return None, (
            f"gh api graphql printed {json_type(data.get('data'))} as `data`, "
            "where a JSON object was expected"
        )
    return data["data"], None


ITERATIONS_QUERY = (
    "query($id: ID!) { node(id: $id) { ... on ProjectV2IterationField {"
    " configuration { iterations { id title startDate duration } } } } }"
)
CARD_ITERATION_QUERY = (
    "query($id: ID!, $field: String!) { node(id: $id) { ... on ProjectV2Item {"
    " fieldValueByName(name: $field) {"
    " ... on ProjectV2ItemFieldIterationValue { title } } } } }"
)


def _current(entries: list[dict[str, Any]], day: datetime.date) -> dict[str, Any] | None:
    for entry in entries:
        start = datetime.date.fromisoformat(entry["startDate"])
        if start <= day < start + datetime.timedelta(days=int(entry["duration"])):
            return entry
    return None


def _set_iteration(
    result: _Result, number: int, project_id: str, fields: list[dict[str, Any]]
) -> None:
    found = [f for f in fields if f.get("type") == "ProjectV2IterationField"]
    if not found:
        return
    n = result.issue.number
    if len(found) > 1:
        result.iteration_action = "skipped"
        result.say.append(
            f"Project #{number} has several iteration fields, so #{n} gets no iteration. "
            "Set it by hand."
        )
        return
    iteration_field = found[0]
    try:
        data, error = _graphql(ITERATIONS_QUERY, id=iteration_field["id"])
        if error:
            raise _Skip(error)
        config = ((data or {}).get("node") or {}).get("configuration") or {}
        entries = config.get("iterations") or []
        data, error = _graphql(
            CARD_ITERATION_QUERY, id=str(result.item_id), field=iteration_field["name"]
        )
        if error:
            raise _Skip(error)
        value = ((data or {}).get("node") or {}).get("fieldValueByName")
        if value and value.get("title"):
            result.iteration_action = "kept"
            result.iteration_title = value["title"]
            return
        day = today()
        current = _current(entries, day)
        if current is None:
            result.iteration_action = "skipped"
            result.say.append(
                f"Project #{number} has no iteration covering {day.isoformat()}, so #{n} "
                "gets no iteration. Add one to have started work counted."
            )
            return
        error = _gh_ok(
            "project", "item-edit", "--project-id", project_id, "--id", str(result.item_id),
            "--field-id", iteration_field["id"], "--iteration-id", current["id"],
        )  # fmt: skip
        if error:
            raise _Skip(error)
        result.iteration_action = "set"
        result.iteration_title = current["title"]
    except _Skip as exc:
        result.iteration_action = "skipped"
        result.say.append(f"#{n} got no iteration: {exc}")


def move(issue: GitHubIssue, slug: str, bindings: Bindings) -> dict[str, Any]:
    result = _Result(issue=issue, stage=slug)
    if bindings.is_unknown("Board"):
        result.say.append(
            "`Board` is `unknown` in the bindings, so no card is being moved. Name the "
            "board in that row, or rerun `setup`, to get board sync."
        )
        return result.as_json()
    board = board_project(bindings)
    if board is None:
        return result.as_json()
    owner, number = board
    result.project = f"{owner}/{number}"
    name = option_name(slug, bindings)

    project, error = _gh_json("project", "view", str(number), "--owner", owner, "--format", "json")
    fields_out = None
    if error is None:
        fields_out, error = _gh_json(
            "project", "field-list", str(number), "--owner", owner,
            "--format", "json", "--limit", "100",
        )  # fmt: skip
    if error is not None:
        result.say.append(
            f"The `Board` row names project #{number} of `{owner}`, and it could not be "
            f"read: {error}. Correct the number in that row to get board sync. A token "
            "without the `project` scope reads the same: `gh auth refresh -s project` "
            "grants it."
        )
        return result.as_json()
    project_id = str((project or {}).get("id"))
    fields = (fields_out or {}).get("fields") or []

    status_field = next((f for f in fields if f.get("name") == "Status"), None)
    if status_field is None:
        result.say.append(
            f"Project #{number} has no `Status` field, so no card is being moved. Add the "
            "field, or name another project in the `Board` row."
        )
        return result.as_json()
    option = next(
        (o for o in status_field.get("options") or [] if o.get("name", "").lower() == name.lower()),
        None,
    )
    if option is None:
        result.say.append(
            f"Project #{number} has no `{name}` status (stage `{slug}`), so the ticket stays "
            "where it is. Add the option to get this move."
        )
        return result.as_json()

    url = f"https://github.com/{issue.slug}/issues/{issue.number}"
    card, error = _gh_json(
        "project", "item-add", str(number), "--owner", owner, "--url", url, "--format", "json"
    )
    if error is None:
        result.item_id = str((card or {}).get("id"))
        error = _gh_ok(
            "project", "item-edit", "--project-id", project_id, "--id", result.item_id,
            "--field-id", status_field["id"], "--single-select-option-id", option["id"],
        )  # fmt: skip
    if error is not None:
        result.say.append(f"The card for #{issue.number} could not be moved to `{name}`: {error}")
        return result.as_json()
    result.moved = True
    result.status = option["name"]

    if slug == ITERATION_STAGE:
        _set_iteration(result, number, project_id, fields)
    return result.as_json()


_SLUGS = ", ".join(STAGES)

MOVE_HELP = f"""\
Usage:
  sdlc-tools board move <ref> <stage> [--repo <dir>]

Move a GitHub issue's card to a stage's Status on the project the bindings'
`Board` row names. The issue gets a card when it has none. A move to
in-progress also puts the card in the iteration covering today.

Arguments:
  <ref>         A GitHub issue URL, owner/repo#N as `tracker resolve`
                prints it, or an issue number (`12`, `#12`) of the
                repository whose `origin` remote is on GitHub. A Jira key or
                URL is refused: see Refuses.
  <stage>       One of: {_SLUGS}.
  --repo <dir>  A path inside the repository whose bindings and `origin`
                apply. Default: the current directory.

Rules:
  The Board row holds the project's owner and number. Every ID comes from
  the live project on each run: the project, its Status field and the
  stage's option.
  A stage matches the Status option whose name is the stage's name,
  ignoring case: in-progress matches `In progress` or `In Progress`,
  in-review `In review`, ready `Ready`, backlog `Backlog`.
  A Board row that is absent, or names no project, skips the move without
  a word. A row reading `unknown` skips it with a line in `say`.
  Iteration, in-progress only: a project with no iteration field skips it
  without a word. A card with an iteration keeps it. Otherwise the card
  gets the iteration whose dates cover today's local date: startDate on
  or before today, startDate plus duration days after today.
  A failed lookup or write never stops the run: the move or the iteration
  is skipped, and `say` holds the line to tell the human.

Output:
  JSON on stdout:
    ref        owner/repo#N
    stage      the slug moved to
    project    owner/number from the Board row, or null without one
    moved      true once the card's Status is set
    itemId     the card's project item ID, or null before item-add
    status     the Status option set on the card, or null
    iteration  {{action, title}}: action is set, kept (the card had one,
               named in title), skipped (a line in say) or none (not
               in-progress, no iteration field, or the card did not move)
    say        the lines to tell the human, each once per session; empty
               when there is nothing to say

Exit codes:
  0  Printed, moved or skipped. Every skip is in the output.
  1  gh is not installed. The error is on stderr.
  2  Wrong call: an unknown <stage>, or a Jira or malformed <ref>.

Refuses:
  A Jira key or URL, with exit 2. When the `Issue tracker` row accepts it,
  the hint is the Jira MCP call to make instead, jira_transition(issueKey:
  "<KEY>", transition: "<the recorded status>"), as manage-jira-ticket's
  "Move the ticket" says. Otherwise the hint is `tracker resolve`'s
  question, and a URL on another Jira site is a hard stop.

Example:
  uv run --project "$T" sdlc-tools board move 12 in-progress
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

MOVE_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "ref": {"type": "string"},
        "stage": {"enum": list(STAGES)},
        "project": {"type": ["string", "null"]},
        "moved": {"type": "boolean"},
        "itemId": {"type": ["string", "null"]},
        "status": {"type": ["string", "null"]},
        "iteration": {
            "type": "object",
            "properties": {
                "action": {"enum": ["set", "kept", "skipped", "none"]},
                "title": {"type": ["string", "null"]},
            },
            "required": ["action", "title"],
            "additionalProperties": False,
        },
        "say": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["ref", "stage", "project", "moved", "itemId", "status", "iteration", "say"],
    "additionalProperties": False,
}


def run_move(args: list[str]) -> int:
    parsed = parse("board move", args, required=("ref", "stage"), options=("--repo",))
    ref, slug = parsed.positionals
    if slug not in STAGES:
        raise UsageError(
            f"board move: unknown stage {slug!r}",
            f"pass one of: {_SLUGS}",
        )
    repo = Path(parsed.options.get("--repo", ".")).resolve()
    issue = github_issue(ref, repo, "board move", jira_hint=_jira_transition_hint)
    bindings = read_bindings(repo_root(repo))
    print(json.dumps(move(issue, slug, bindings), indent=2))
    return 0
