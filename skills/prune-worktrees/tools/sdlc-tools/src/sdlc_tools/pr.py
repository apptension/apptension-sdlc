"""`sdlc-tools pr status`: one poll of a pull request, as pr-checks reads it."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .bindings import Bindings, read_bindings, repo_root
from .cliargs import parse
from .errors import ToolError, UsageError
from .github import gh, gh_try, graphql
from .tracker import _origin_url, origin_slug

REVIEW_CHECK = "Automated Code Review"
BOT_LOGINS = frozenset({"github-actions[bot]", "github-actions"})
DEFAULT_CAP = 3

# A check run passed with one of these conclusions; any other completed one failed.
PASSED = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})
# Only these failures can be inherited from the base branch.
INHERITABLE = frozenset({"FAILURE", "TIMED_OUT", "STARTUP_FAILURE"})
# The review states of a submitted review. PENDING is a draft nobody sent.
SUBMITTED = frozenset({"COMMENTED", "APPROVED", "CHANGES_REQUESTED"})

_PR_URL = re.compile(
    r"^https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)(?:[/?#].*)?$",
    re.IGNORECASE,
)
_SLUG = re.compile(r"^([\w.-]+)/([\w.-]+)#(\d+)$")
_NUMBER = re.compile(r"^#?(\d+)$")


@dataclass(frozen=True)
class PullRef:
    owner: str
    repo: str
    number: int

    @property
    def ref(self) -> str:
        return f"{self.owner}/{self.repo}#{self.number}"

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.repo}"


def _not_a_pr(ref: str) -> UsageError:
    return UsageError(
        f"{ref} is not a pull request. pr status reads a pull request.",
        'did you mean the ticket? Read it with the tracker skill\'s "Read the ticket". '
        "For the pull request, pass its number or URL.",
    )


def parse_ref(ref: str, repo: Path) -> PullRef:
    """A pull request number, `#N`, `owner/repo#N` or URL. Anything else exits 2."""
    text = ref.strip()
    for pattern in (_PR_URL, _SLUG):
        match = pattern.match(text)
        if match:
            return PullRef(match.group(1), match.group(2), int(match.group(3)))
    match = _NUMBER.match(text)
    if not match:
        raise _not_a_pr(ref)
    slug = origin_slug(_origin_url(repo_root(repo)))
    if slug is None:
        raise UsageError(
            f"{ref} names no repository, and this checkout has no GitHub `origin` remote",
            "pass the pull request's URL, or owner/repo#N",
        )
    return PullRef(slug[0], slug[1], int(match.group(1)))


# --- reading GitHub ------------------------------------------------------

_PAGE = "pageInfo { hasNextPage endCursor }"
_COMMENT = "databaseId url author { login } body createdAt pullRequestReview { state }"
PR_QUERY = (
    "query($o: String!, $r: String!, $n: Int!, $after: String) {"
    " repository(owner: $o, name: $r) { pullRequest(number: $n) {"
    " number url state isDraft author { login } headRefOid baseRefName"
    " mergeable mergeStateStatus"
    f" reviewThreads(first: 100, after: $after) {{ {_PAGE} nodes {{"
    " id isResolved isOutdated path line"
    f" comments(first: 100) {{ {_PAGE} nodes {{ {_COMMENT} }} }} }} }} }} }} }}"
)
THREAD_COMMENTS_QUERY = (
    "query($id: ID!, $after: String) { node(id: $id) { ... on PullRequestReviewThread {"
    f" comments(first: 100, after: $after) {{ {_PAGE} nodes {{ {_COMMENT} }} }} }} }} }}"
)
_RUNS = f"{_PAGE} nodes {{ name status conclusion }}"
_ALL = "filterBy: {checkType: ALL}"
CHECKS_QUERY = (
    "query($o: String!, $r: String!, $ref: String!, $after: String) {"
    " repository(owner: $o, name: $r) { object(expression: $ref) { ... on Commit {"
    " status { contexts { context state } }"
    f" checkSuites(first: 50, after: $after) {{ {_PAGE} nodes {{"
    " id databaseId workflowRun { databaseId workflow { resourcePath } }"
    f" latest: checkRuns(first: 100) {{ {_RUNS} }}"
    f" all: checkRuns(first: 100, {_ALL}) {{ {_RUNS} }} }} }} }} }} }} }}"
)
SUITE_RUNS_QUERY = {
    alias: (
        "query($id: ID!, $after: String) { node(id: $id) { ... on CheckSuite {"
        f" runs: checkRuns(first: 100, after: $after{extra}) {{ {_RUNS} }} }} }} }}"
    )
    for alias, extra in (("latest", ""), ("all", f", {_ALL}"))
}


def _rest_lines(*args: str) -> list[str]:
    return [line for line in gh("api", "--paginate", *args).splitlines() if line.strip()]


def _rest_json_lines(path: str, jq: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in _rest_lines(path, "--jq", jq)]


def _pull_request(pull: PullRef, after: str | None = None) -> dict[str, Any]:
    try:
        data = graphql(PR_QUERY, o=pull.owner, r=pull.repo, n=pull.number, after=after)
    except ToolError as exc:
        if "Could not resolve to a PullRequest" in str(exc):
            raise _not_a_pr(str(pull.number)) from exc
        raise
    node = (data.get("repository") or {}).get("pullRequest")
    if not isinstance(node, dict):
        raise _not_a_pr(str(pull.number))
    return node


def _rest_of_comments(thread_id: str, cursor: str) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    while cursor:
        connection = graphql(THREAD_COMMENTS_QUERY, id=thread_id, after=cursor)["node"]["comments"]
        nodes += connection["nodes"]
        info = connection["pageInfo"]
        cursor = info["endCursor"] if info["hasNextPage"] else ""
    return nodes


def read_pull_request(pull: PullRef) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The pull request's fields, and every review thread with every comment."""
    node = _pull_request(pull)
    threads: list[dict[str, Any]] = []
    connection = node["reviewThreads"]
    while True:
        threads += connection["nodes"]
        info = connection["pageInfo"]
        if not info["hasNextPage"]:
            break
        connection = _pull_request(pull, info["endCursor"])["reviewThreads"]
    for thread in threads:
        comments = thread["comments"]
        if comments["pageInfo"]["hasNextPage"]:
            comments["nodes"] = comments["nodes"] + _rest_of_comments(
                thread["id"], comments["pageInfo"]["endCursor"]
            )
    return node, threads


@dataclass(frozen=True)
class Run:
    workflow: str
    name: str
    status: str
    conclusion: str | None
    # The id of the check suite holding the run. Ids grow, so the higher
    # one is the newer suite. 0 for a commit status, which has no suite.
    suite: int = 0

    def as_json(self) -> dict[str, Any]:
        return {
            "workflow": self.workflow,
            "name": self.name,
            "status": self.status,
            "conclusion": self.conclusion,
        }

    @property
    def pair(self) -> tuple[str, str]:
        return (self.workflow, self.name)

    @property
    def completed(self) -> bool:
        return self.status == "COMPLETED"


@dataclass
class Checks:
    """A commit's check runs: the latest run of each check, and every run."""

    latest: list[Run]
    all: list[Run]


def workflow_path(resource_path: str | None) -> str:
    """`/<owner>/<repo>/actions/workflows/<file>` as `.github/workflows/<file>`."""
    if not resource_path or "/actions/workflows/" not in resource_path:
        return ""
    return ".github/workflows/" + resource_path.split("/actions/workflows/", 1)[1]


def latest_per_check(runs: list[Run]) -> list[Run]:
    """Each workflow file and name pair's runs from its newest check suite only.

    A workflow that runs on several events, such as `opened` and `edited`,
    gets one check suite per event, so one check can have a run in each, and
    the newer suite's runs replace the older ones. Within one suite every run
    stays: two jobs of one workflow run can share a display name, and each
    one's conclusion counts.
    """
    newest: dict[tuple[str, str], int] = {}
    for run in runs:
        newest[run.pair] = max(newest.get(run.pair, run.suite), run.suite)
    return [run for run in runs if run.suite == newest[run.pair]]


def _suite_runs(suite: dict[str, Any], alias: str) -> list[dict[str, Any]]:
    connection = suite[alias]
    nodes = list(connection["nodes"])
    while connection["pageInfo"]["hasNextPage"]:
        cursor = connection["pageInfo"]["endCursor"]
        connection = graphql(SUITE_RUNS_QUERY[alias], id=suite["id"], after=cursor)["node"]["runs"]
        nodes += connection["nodes"]
    return nodes


def _job_runs(pull: PullRef, run_id: int, workflow: str, suite: int) -> list[Run]:
    """Every job of a workflow run's latest attempt, two jobs with one name included.

    GitHub's LATEST check-run view keeps one run per name, which hides a
    second job with the same display name. The run's job list keeps each job
    and drops only the jobs of earlier attempts.
    """
    jobs = _rest_json_lines(
        f"repos/{pull.slug}/actions/runs/{run_id}/jobs?filter=latest&per_page=100",
        ".jobs[] | {name, status, conclusion}",
    )
    return [
        Run(
            workflow,
            job.get("name") or "",
            (job.get("status") or "").upper(),
            (job.get("conclusion") or "").upper() or None,
            suite,
        )
        for job in jobs
    ]


def _suite_checks(pull: PullRef, suite: dict[str, Any]) -> tuple[list[Run], list[Run]]:
    """A check suite's latest runs and every run.

    The latest runs of a GitHub Actions suite come from its workflow run's
    job list; any other suite's from GitHub's LATEST check-run view.
    """
    run = suite.get("workflowRun") or {}
    workflow = workflow_path((run.get("workflow") or {}).get("resourcePath"))
    order = suite.get("databaseId") or 0

    def runs(alias: str) -> list[Run]:
        return [
            Run(workflow, n["name"], n["status"], n.get("conclusion"), order)
            for n in _suite_runs(suite, alias)
        ]

    if run.get("databaseId"):
        return _job_runs(pull, run["databaseId"], workflow, order), runs("all")
    return runs("latest"), runs("all")


def _context_run(context: dict[str, Any]) -> Run:
    state = context.get("state") or "PENDING"
    done = state not in ("PENDING", "EXPECTED")
    return Run(
        workflow="",
        name=context.get("context") or "",
        status="COMPLETED" if done else state,
        conclusion=state if done else None,
    )


def read_checks(pull: PullRef, ref: str) -> Checks:
    """Every check run and commit status on `ref`, with each run's workflow file."""
    checks = Checks(latest=[], all=[])
    cursor: str | None = None
    while True:
        data = graphql(CHECKS_QUERY, o=pull.owner, r=pull.repo, ref=ref, after=cursor)
        commit = (data.get("repository") or {}).get("object")
        if not isinstance(commit, dict) or "checkSuites" not in commit:
            return checks
        if cursor is None:
            contexts = [_context_run(c) for c in (commit.get("status") or {}).get("contexts", [])]
            checks.latest += contexts
            checks.all += contexts
        connection = commit["checkSuites"]
        for suite in connection["nodes"]:
            latest, every = _suite_checks(pull, suite)
            checks.latest += latest
            checks.all += every
        if not connection["pageInfo"]["hasNextPage"]:
            checks.latest = latest_per_check(checks.latest)
            return checks
        cursor = connection["pageInfo"]["endCursor"]


# --- the rules -----------------------------------------------------------


def _can_inherit(run: Run) -> bool:
    return bool(run.workflow) and run.completed and run.conclusion in INHERITABLE


def _inherited(run: Run, head: Checks, base: Checks, changed: set[str]) -> bool:
    """Red on the base too: same workflow file and name, each run once on either commit."""
    if not _can_inherit(run) or run.workflow in changed:
        return False
    if Counter(r.pair for r in head.all)[run.pair] != 1:
        return False
    on_base = [r for r in base.all if r.pair == run.pair]
    return len(on_base) == 1 and _can_inherit(on_base[0])


def needs_base(head: Checks) -> bool:
    """Whether any failure on the head could be inherited, so the base is worth reading."""
    return any(_can_inherit(run) for run in head.latest)


def ci_verdict(
    head: Checks,
    base: Checks,
    changed: set[str],
    *,
    review_check_expected: bool,
    no_ci: bool,
) -> dict[str, Any]:
    failing: list[Run] = []
    pending: list[Run] = []
    inherited: list[Run] = []
    for run in head.latest:
        if not run.completed:
            pending.append(run)
        elif run.conclusion in PASSED:
            continue
        elif _inherited(run, head, base, changed):
            inherited.append(run)
        else:
            failing.append(run)
    if review_check_expected and not any(r.name == REVIEW_CHECK for r in head.latest):
        pending.append(Run("", REVIEW_CHECK, "ABSENT", None))
    if failing:
        state = "red"
    elif pending:
        state = "pending"
    elif not head.latest:
        state = "green" if no_ci else "none"
    else:
        state = "green"
    return {
        "state": state,
        "checks": [r.as_json() for r in head.latest],
        "failing": [r.as_json() for r in failing],
        "pending": [r.as_json() for r in pending],
        "inherited": [
            {"workflow": r.workflow, "name": r.name, "conclusion": r.conclusion} for r in inherited
        ],
    }


def _comment_row(comment: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": comment.get("databaseId"),
        "author": (comment.get("author") or {}).get("login") or "",
        "body": comment.get("body") or "",
        "createdAt": comment.get("createdAt") or "",
        "reviewState": (comment.get("pullRequestReview") or {}).get("state"),
    }


def _answered(rows: list[dict[str, Any]], author: str) -> bool:
    """A reply from the pull request's author sits after the reviewer's last submitted comment."""
    submitted = [r for r in rows if r["reviewState"] in SUBMITTED]
    reviewer = [i for i, r in enumerate(submitted) if r["author"] != author]
    if not reviewer:
        return True
    return any(r["author"] == author for r in submitted[reviewer[-1] + 1 :])


def thread_report(threads: list[dict[str, Any]], author: str) -> dict[str, Any]:
    out: list[dict[str, Any]] = []
    unanswered: list[int] = []
    unknown: list[dict[str, Any]] = []
    for thread in threads:
        nodes = thread["comments"]["nodes"]
        rows = [_comment_row(c) for c in nodes]
        row = {
            "id": rows[0]["id"] if rows else None,
            "url": nodes[0].get("url") if nodes else None,
            "path": thread.get("path"),
            "line": thread.get("line"),
            "isResolved": bool(thread.get("isResolved")),
            "isOutdated": bool(thread.get("isOutdated")),
            "answered": _answered(rows, author),
            "comments": rows,
        }
        out.append(row)
        if row["isResolved"]:
            continue
        if not row["answered"]:
            unanswered.append(row["id"])
        for comment, raw in zip(rows, nodes, strict=True):
            if raw.get("pullRequestReview") is None:
                unknown.append(
                    {"id": comment["id"], "url": raw.get("url"), "author": comment["author"]}
                )
    return {"threads": out, "unanswered": unanswered, "unknownState": unknown}


def automated_rounds(reviews: list[dict[str, Any]], head: str, cap: int | None) -> dict[str, Any]:
    """The automated review workflow's own rule: submitted github-actions[bot] reviews."""
    bot = [r for r in reviews if r.get("login") in BOT_LOGINS and r.get("submittedAt")]
    return {
        "count": len(bot),
        "cap": cap,
        "onHead": any(r.get("commit") == head for r in bot),
        "capExhausted": cap is not None and len(bot) >= cap,
    }


def parse_trigger(row: str) -> tuple[str, str | None]:
    """The trigger comment (the row's first backticked text) and the `answered by` account."""
    spans = re.findall(r"`([^`]+)`", row)
    account = re.search(r"answered by\s+`([^`]+)`", row)
    comment = spans[0] if spans else row.strip()
    return comment, account.group(1) if account else None


def trigger_state(
    row: str, comments: list[dict[str, Any]], reviews: list[dict[str, Any]]
) -> dict[str, Any]:
    comment, account = parse_trigger(row)
    posted = [c["createdAt"] for c in comments if (c.get("body") or "").strip() == comment]
    posted_at = max(posted) if posted else None
    if posted_at is None:
        outstanding: bool | None = False
    elif account is None:
        outstanding = None
    else:
        outstanding = not any(
            r.get("login") == account and (r.get("submittedAt") or "") > posted_at for r in reviews
        )
    return {
        "comment": comment,
        "account": account,
        "postedAt": posted_at,
        "outstanding": outstanding,
    }


def signals(
    rounds: dict[str, Any], trigger: dict[str, Any] | None, reviewer_unknown: bool
) -> list[str]:
    """Why no automated round can arrive. Empty while a posted trigger awaits its review."""
    if trigger is not None and trigger["outstanding"] is not False:
        return []
    found: list[str] = []
    if rounds["onHead"]:
        found.append("review-on-head")
    if rounds["capExhausted"]:
        found.append("cap-exhausted")
    if trigger is not None:
        found.append("manual-trigger")
    elif reviewer_unknown:
        found.append("no-automated-reviewer")
    return found


def waiting_on(
    node: dict[str, Any],
    ci: dict[str, Any],
    threads: dict[str, Any],
    trigger: dict[str, Any] | None,
    found: list[str],
) -> list[str]:
    """One line per unmet settled condition. Empty means settled."""
    lines: list[str] = []
    if node["state"] != "OPEN":
        lines.append(f"state: the pull request is {node['state']}")
    mergeable = node.get("mergeable")
    if mergeable != "MERGEABLE":
        why = (
            "merge the base branch in"
            if mergeable == "CONFLICTING"
            else "GitHub is still computing it"
        )
        lines.append(f"mergeability: {mergeable} ({node.get('mergeStateStatus')}): {why}")
    if ci["state"] in ("red", "pending"):
        names = ", ".join(r["name"] for r in ci["failing" if ci["state"] == "red" else "pending"])
        lines.append(f"ci: {ci['state']}: {names}")
    elif ci["state"] == "none":
        lines.append("ci: no checks on the head")
    if threads["unanswered"]:
        lines.append(f"threads: {len(threads['unanswered'])} unanswered")
    if threads["unknownState"]:
        lines.append(f"threads: {len(threads['unknownState'])} comments with no review state")
    if trigger is not None and trigger["outstanding"] is True:
        lines.append(
            f"review: the manual trigger posted at {trigger['postedAt']} awaits a review "
            f"from {trigger['account']}"
        )
    elif trigger is not None and trigger["outstanding"] is None:
        lines.append(
            f"review: the manual trigger posted at {trigger['postedAt']} awaits the human's "
            "word that its round arrived"
        )
    elif not found:
        lines.append("review: an automated round can still arrive")
    return lines


# --- the command ---------------------------------------------------------


def read_cap(pull: PullRef) -> int | None:
    """AUTOMATED_REVIEW_ROUNDS: 3 when unset, None when unreadable or not a positive integer."""
    result = gh_try(
        "api", f"repos/{pull.slug}/actions/variables/AUTOMATED_REVIEW_ROUNDS", "--jq", ".value"
    )
    if result.returncode != 0:
        return DEFAULT_CAP if "HTTP 404" in (result.stderr or "") else None
    value = result.stdout.strip()
    return int(value) if value.isdigit() and int(value) > 0 else None


def _reviews(pull: PullRef) -> list[dict[str, Any]]:
    return _rest_json_lines(
        f"repos/{pull.slug}/pulls/{pull.number}/reviews",
        ".[] | {login: .user.login, submittedAt: .submitted_at, commit: .commit_id}",
    )


def _ci(pull: PullRef, head_oid: str, base_ref: str, bindings: Bindings) -> dict[str, Any]:
    head = read_checks(pull, head_oid)
    base, changed = Checks(latest=[], all=[]), set()
    if needs_base(head):
        base = read_checks(pull, base_ref)
        changed = set(
            _rest_lines(f"repos/{pull.slug}/pulls/{pull.number}/files", "--jq", ".[].filename")
        )
    reviewer = bindings.value("Automated reviewer")
    ci_provider = (bindings.value("CI provider") or "").strip("` ").lower()
    return ci_verdict(
        head,
        base,
        changed,
        review_check_expected=reviewer is not None
        and not bindings.is_unknown("Automated reviewer"),
        no_ci=ci_provider == "none",
    )


def status(pull: PullRef, bindings: Bindings) -> dict[str, Any]:
    node, raw_threads = read_pull_request(pull)
    author = (node.get("author") or {}).get("login") or ""
    ci = _ci(pull, node["headRefOid"], node["baseRefName"], bindings)
    threads = thread_report(raw_threads, author)
    reviews = _reviews(pull)
    rounds = automated_rounds(reviews, node["headRefOid"], read_cap(pull))
    row = bindings.value("Manual review trigger")
    trigger = None
    if row:
        comments = _rest_json_lines(
            f"repos/{pull.slug}/issues/{pull.number}/comments",
            ".[] | {body, createdAt: .created_at}",
        )
        trigger = trigger_state(row, comments, reviews)
    found = signals(rounds, trigger, bindings.is_unknown("Automated reviewer"))
    waiting = waiting_on(node, ci, threads, trigger, found)
    return {
        "ref": pull.ref,
        "url": node.get("url"),
        "state": node["state"],
        "isDraft": bool(node.get("isDraft")),
        "author": author,
        "headRefOid": node["headRefOid"],
        "baseRefName": node["baseRefName"],
        "mergeable": node.get("mergeable"),
        "mergeStateStatus": node.get("mergeStateStatus"),
        "ci": ci,
        "threads": threads,
        "automatedReview": rounds,
        "manualTrigger": trigger,
        "signals": found,
        "settled": not waiting,
        "waitingOn": waiting,
    }


STATUS_HELP = """\
Usage:
  sdlc-tools pr status <pr> [--repo <dir>]

Read one poll of a GitHub pull request, as pr-checks reads it: mergeability,
CI with inherited failures, every review thread and whether it is answered,
the automated review rounds, and whether the pull request is settled. Every
connection is read to its last page. It writes nothing.

Arguments:
  <pr>          A pull request number (`7`, `#7`) of the repository whose
                `origin` remote is on GitHub, owner/repo#N, or a pull
                request URL.
  --repo <dir>  A path inside the repository whose bindings and `origin`
                apply. Default: the current directory.

Rules:
  CI      Each check's runs in its newest check suite decide: for GitHub
          Actions, every job of the workflow run's latest attempt, two jobs
          with one name included. SUCCESS, NEUTRAL and SKIPPED pass. A
          failure is inherited when the same workflow file and check name
          ran once on the head and once on the base branch tip, and failed
          on both (FAILURE, TIMED_OUT, STARTUP_FAILURE).
          Never inherited: a check with no workflow file, a workflow file
          the pull request changes. With `Automated reviewer` naming a
          reviewer, an absent `Automated Code Review` check is pending. A
          head with no checks is `none`, or green when `CI provider` is none.
  Threads Only comments of a submitted review count (COMMENTED, APPROVED,
          CHANGES_REQUESTED). A thread is answered once the pull request's
          author replied after the reviewer's last comment. A comment with
          no review state is listed under unknownState.
  Rounds  Submitted github-actions[bot] reviews. onHead: any of them is on
          the head commit. The cap is AUTOMATED_REVIEW_ROUNDS, 3 when unset,
          null when unreadable.

Output:
  JSON on stdout:
    ref, url, state     owner/repo#N, its URL, OPEN, CLOSED or MERGED
    isDraft, author     the draft flag and the author's login
    headRefOid          the head commit
    baseRefName         the branch it merges into
    mergeable           MERGEABLE, CONFLICTING or UNKNOWN
    mergeStateStatus    CLEAN, DIRTY, BEHIND, BLOCKED, UNSTABLE, ...
    ci                  {state: green, pending, red or none; checks;
                        failing; pending; inherited}
    threads             {threads: every thread with its comments, resolved
                        ones included; unanswered: the root comment ids of
                        unresolved, unanswered threads; unknownState}
    automatedReview     {count, cap, onHead, capExhausted}
    manualTrigger       null without a `Manual review trigger` row, or
                        {comment, account, postedAt, outstanding}
    signals             why no automated round can arrive: review-on-head,
                        cap-exhausted, manual-trigger, no-automated-reviewer.
                        Empty while a posted trigger is outstanding
    settled             true when nothing in waitingOn is left
    waitingOn           one line per unmet condition

Exit codes:
  0  Printed.
  1  A gh call failed. The gh error is on stderr.
  2  Wrong call: a reference that is not a pull request, or a bare number
     with no GitHub `origin` remote.

Refuses:
  A reference that is not a pull request, such as a ticket key or an issue
  URL, with exit 2. The hint asks whether the ticket was meant: read it
  with the tracker skill's "Read the ticket".

Example:
  uv run --project "$T" sdlc-tools pr status 7
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

_RUN = {
    "type": "object",
    "properties": {
        "workflow": {"type": "string"},
        "name": {"type": "string"},
        "status": {"type": "string"},
        "conclusion": {"type": ["string", "null"]},
    },
    "required": ["workflow", "name", "status", "conclusion"],
    "additionalProperties": False,
}
_RUNS_ARRAY = {"type": "array", "items": _RUN}
_THREAD = {
    "type": "object",
    "properties": {
        "id": {"type": ["integer", "null"]},
        "url": {"type": ["string", "null"]},
        "path": {"type": ["string", "null"]},
        "line": {"type": ["integer", "null"]},
        "isResolved": {"type": "boolean"},
        "isOutdated": {"type": "boolean"},
        "answered": {"type": "boolean"},
        "comments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": ["integer", "null"]},
                    "author": {"type": "string"},
                    "body": {"type": "string"},
                    "createdAt": {"type": "string"},
                    "reviewState": {"type": ["string", "null"]},
                },
                "required": ["id", "author", "body", "createdAt", "reviewState"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["id", "url", "path", "line", "isResolved", "isOutdated", "answered", "comments"],
    "additionalProperties": False,
}
_STRING = {"type": "string"}
_NULLABLE = {"type": ["string", "null"]}
STATUS_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "ref": _STRING,
        "url": _NULLABLE,
        "state": {"enum": ["OPEN", "CLOSED", "MERGED"]},
        "isDraft": {"type": "boolean"},
        "author": _STRING,
        "headRefOid": _STRING,
        "baseRefName": _STRING,
        "mergeable": _NULLABLE,
        "mergeStateStatus": _NULLABLE,
        "ci": {
            "type": "object",
            "properties": {
                "state": {"enum": ["green", "pending", "red", "none"]},
                "checks": _RUNS_ARRAY,
                "failing": _RUNS_ARRAY,
                "pending": _RUNS_ARRAY,
                "inherited": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "workflow": _STRING,
                            "name": _STRING,
                            "conclusion": _STRING,
                        },
                        "required": ["workflow", "name", "conclusion"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["state", "checks", "failing", "pending", "inherited"],
            "additionalProperties": False,
        },
        "threads": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "items": _THREAD},
                "unanswered": {"type": "array", "items": {"type": ["integer", "null"]}},
                "unknownState": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": ["integer", "null"]},
                            "url": _NULLABLE,
                            "author": _STRING,
                        },
                        "required": ["id", "url", "author"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["threads", "unanswered", "unknownState"],
            "additionalProperties": False,
        },
        "automatedReview": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "minimum": 0},
                "cap": {"type": ["integer", "null"]},
                "onHead": {"type": "boolean"},
                "capExhausted": {"type": "boolean"},
            },
            "required": ["count", "cap", "onHead", "capExhausted"],
            "additionalProperties": False,
        },
        "manualTrigger": {
            "oneOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "properties": {
                        "comment": _STRING,
                        "account": _NULLABLE,
                        "postedAt": _NULLABLE,
                        "outstanding": {"type": ["boolean", "null"]},
                    },
                    "required": ["comment", "account", "postedAt", "outstanding"],
                    "additionalProperties": False,
                },
            ]
        },
        "signals": {
            "type": "array",
            "items": {
                "enum": [
                    "review-on-head",
                    "cap-exhausted",
                    "manual-trigger",
                    "no-automated-reviewer",
                ]
            },
        },
        "settled": {"type": "boolean"},
        "waitingOn": {"type": "array", "items": _STRING},
    },
    "required": [
        "ref",
        "url",
        "state",
        "isDraft",
        "author",
        "headRefOid",
        "baseRefName",
        "mergeable",
        "mergeStateStatus",
        "ci",
        "threads",
        "automatedReview",
        "manualTrigger",
        "signals",
        "settled",
        "waitingOn",
    ],
    "additionalProperties": False,
}


def run_status(args: list[str]) -> int:
    parsed = parse("pr status", args, required=("pr",), options=("--repo",))
    repo = Path(parsed.options.get("--repo", ".")).resolve()
    pull = parse_ref(parsed.positionals[0], repo)
    print(json.dumps(status(pull, read_bindings(repo_root(repo))), indent=2))
    return 0
