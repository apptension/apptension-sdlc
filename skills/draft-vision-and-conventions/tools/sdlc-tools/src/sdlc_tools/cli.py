"""The `sdlc-tools` entry point: dispatch, `--help` and `--schema`.

Each command is a row in `COMMANDS`. A row is a `Command`, run as
`sdlc-tools <command>`, or a `Group` of commands, run as
`sdlc-tools <group> <command>`. The top help lists `TOPICS`, one line each,
and `sdlc-tools <topic> --help` lists a topic's commands, so the top help
stays one screen however many commands ship. A topic only lists commands:
each command runs by its own name. Help text is fixed: no colour, no pager and
no width that depends on the terminal, so an agent reads the same text on
every host.
"""

from __future__ import annotations

import difflib
import json
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from . import (
    auto_merge,
    auto_merge_ready,
    bindings,
    board,
    evidence,
    hooks,
    inspect,
    install_record,
    iteration,
    overlay,
    pr,
    provenance,
    prune_worktrees,
    recall,
    repo_check,
    scope,
    setup_audit,
    system_diff,
    ticket,
    tracker,
)
from .errors import ToolError, UsageError

__all__ = ["COMMANDS", "TOPICS", "Command", "Group", "Topic", "UsageError", "main"]


@dataclass(frozen=True)
class Command:
    name: str
    summary: str
    help: str
    run: Callable[[list[str]], int]
    # The JSON Schema of the command's stdout. None for a text command.
    schema: Mapping[str, object] | None = None


@dataclass(frozen=True)
class Group:
    name: str
    summary: str
    trackers: str
    commands: Mapping[str, Command | Group] = field(default_factory=dict)


@dataclass(frozen=True)
class Topic:
    name: str
    summary: str
    # Each member is a command's full name, such as "ticket read".
    members: tuple[str, ...]


Registry = Mapping[str, Command | Group]
Topics = Mapping[str, Topic]

COMMANDS: Registry = {
    "prune-worktrees": Command(
        name="prune-worktrees",
        summary="Remove worktrees whose pull requests merged",
        help=prune_worktrees.HELP,
        run=prune_worktrees.run,
    ),
    "bindings": Command(
        name="bindings",
        summary="Read a bindings table, Dev flow bindings by default, as JSON",
        help=bindings.HELP,
        run=bindings.run,
        schema=bindings.SCHEMA,
    ),
    "provenance": Command(
        name="provenance",
        summary="Print the plugin version and bindings hash marker",
        help=provenance.HELP,
        run=provenance.run,
    ),
    "inspect": Command(
        name="inspect",
        summary="Check bindings, overlay, why notes and installed assets",
        help=inspect.HELP,
        run=inspect.run,
        schema=inspect.SCHEMA,
    ),
    "install-record": Command(
        name="install-record",
        summary="Record installed files in .ai/sdlc/installed.json",
        help=install_record.HELP,
        run=install_record.run,
        schema=install_record.SCHEMA,
    ),
    "overlay": Group(
        name="overlay",
        summary="Match changed paths against the repo's overlay and why notes",
        trackers="any: it reads only the repo's files and git",
        commands={
            "match": Command(
                name="overlay match",
                summary="Briefs, why notes and protected paths for the paths",
                help=overlay.MATCH_HELP,
                run=overlay.run_match,
                schema=overlay.MATCH_SCHEMA,
            ),
        },
    ),
    "hook": Group(
        name="hook",
        summary="Run as a harness hook: guard tool calls, add path context",
        trackers="any: it reads only the repo's files",
        commands={
            "guard": Command(
                name="hook guard",
                summary="Deny force-push, hard reset, secret and generated edits",
                help=hooks.GUARD_HELP,
                run=hooks.run_guard_command,
            ),
            "context": Command(
                name="hook context",
                summary="Add the brief or conventions file for a touched path",
                help=hooks.CONTEXT_HELP,
                run=hooks.run_context_command,
            ),
            "flush": Command(
                name="hook flush",
                summary="Antigravity: hand over the messages queued in a turn",
                help=hooks.FLUSH_HELP,
                run=hooks.run_flush_command,
            ),
        },
    ),
    "setup": Group(
        name="setup",
        summary="Audit a repo against the setup checklist",
        trackers="any: it reads the repo's files, git, and gh for labels and projects",
        commands={
            "audit": Command(
                name="setup audit",
                summary="Run every checklist.json probe, print one report",
                help=setup_audit.HELP,
                run=setup_audit.run,
                schema=setup_audit.SCHEMA,
            ),
        },
    ),
    "recall": Group(
        name="recall",
        summary="Search past agent sessions for this repo, secrets hidden",
        trackers="any: it reads Claude Code and Codex session files on this machine",
        commands={
            "search": Command(
                name="recall search",
                summary="Matches from this repo's sessions, 2 KB excerpts",
                help=recall.SEARCH_HELP,
                run=recall.run_search,
                schema=recall.SEARCH_SCHEMA,
            ),
            "show": Command(
                name="recall show",
                summary="One session record in full, secrets hidden",
                help=recall.SHOW_HELP,
                run=recall.run_show,
                schema=recall.SHOW_SCHEMA,
            ),
        },
    ),
    "system-diff": Command(
        name="system-diff",
        summary="Map changed paths to features, contracts and migrations",
        help=system_diff.HELP,
        run=system_diff.run,
        schema=system_diff.SCHEMA,
    ),
    "tracker": Group(
        name="tracker",
        summary="Decide which tracker holds a ticket",
        trackers="GitHub and Jira",
        commands={
            "resolve": Command(
                name="tracker resolve",
                summary="Resolve a reference to a GitHub issue or a Jira key",
                help=tracker.RESOLVE_HELP,
                run=tracker.run_resolve,
                schema=tracker.RESOLVE_SCHEMA,
            ),
        },
    ),
    "repo": Group(
        name="repo",
        summary="Check the local checkout",
        trackers="any: it reads only git",
        commands={
            "check": Command(
                name="repo check",
                summary="Clean working tree, then git fetch origin",
                help=repo_check.HELP,
                run=repo_check.run,
                schema=repo_check.SCHEMA,
            ),
        },
    ),
    "ticket": Group(
        name="ticket",
        summary="Read a GitHub issue, its state and its Plan handoff",
        trackers="GitHub only. A Jira reference exits 2: use the Jira MCP tool",
        commands={
            "read": Command(
                name="ticket read",
                summary="The issue, every comment, every screenshot downloaded",
                help=ticket.READ_HELP,
                run=ticket.run_read,
                schema=ticket.READ_SCHEMA,
            ),
            "state": Command(
                name="ticket state",
                summary="Open or closed, closing pull requests, board Status",
                help=ticket.STATE_HELP,
                run=ticket.run_state,
                schema=ticket.STATE_SCHEMA,
            ),
            "handoff": Command(
                name="ticket handoff",
                summary="The newest Plan handoff, unwrapped",
                help=ticket.HANDOFF_HELP,
                run=ticket.run_handoff,
                schema=ticket.HANDOFF_SCHEMA,
            ),
        },
    ),
    "scope": Group(
        name="scope",
        summary="Hash a ticket body and find its Scope refined comment",
        trackers="GitHub through gh; Jira from a saved jira_get_issue response",
        commands={
            "hash": Command(
                name="scope hash",
                summary="The body hash a Scope refined comment records",
                help=scope.HASH_HELP,
                run=scope.run_hash,
                schema=scope.HASH_SCHEMA,
            ),
            "marker": Command(
                name="scope marker",
                summary="Newest marker, hash match, newer comments, handoff",
                help=scope.MARKER_HELP,
                run=scope.run_marker,
                schema=scope.MARKER_SCHEMA,
            ),
        },
    ),
    "pr": Group(
        name="pr",
        summary="Read a pull request's state for pr-checks",
        trackers="any: it reads GitHub pull requests, whatever holds the ticket",
        commands={
            "status": Command(
                name="pr status",
                summary="Mergeability, CI, threads, rounds, settled",
                help=pr.STATUS_HELP,
                run=pr.run_status,
                schema=pr.STATUS_SCHEMA,
            ),
            "thread": Command(
                name="pr thread",
                summary="One review thread with every comment in full",
                help=pr.THREAD_HELP,
                run=pr.run_thread,
                schema=pr.THREAD_SCHEMA,
            ),
            "evidence": Command(
                name="pr evidence",
                summary="Check verification and review freshness on HEAD",
                help=evidence.PR_EVIDENCE_HELP,
                run=evidence.run_pr_evidence,
                schema=evidence.PR_EVIDENCE_SCHEMA,
            ),
            "auto-merge": Group(
                name="pr auto-merge",
                summary="Check whether a pull request qualifies for auto-merge",
                trackers="any: reads GitHub pull requests via gh, or a local git diff",
                commands={
                    "check": Command(
                        name="pr auto-merge check",
                        summary="Evaluate a pull request against the auto-merge policy",
                        help=auto_merge.CHECK_HELP,
                        run=auto_merge.run_check,
                        schema=auto_merge.CHECK_SCHEMA,
                    ),
                    "ready": Command(
                        name="pr auto-merge ready",
                        summary="Read whether GitHub can auto-merge into a branch",
                        help=auto_merge_ready.HELP,
                        run=auto_merge_ready.run,
                        schema=auto_merge_ready.SCHEMA,
                    ),
                },
            ),
        },
    ),
    "evidence": Group(
        name="evidence",
        summary="Record immutable local verification and review receipts",
        trackers="any: writes append-only receipts under git-path sdlc/evidence",
        commands={
            "record": Group(
                name="evidence record",
                summary="Run verification or log a pre-PR review receipt",
                trackers="any: reads git and runs the configured command locally",
                commands={
                    "verification": Command(
                        name="evidence record verification",
                        summary="Run verification on a clean tree and write a receipt",
                        help=evidence.RECORD_VERIFICATION_HELP,
                        run=evidence.run_record_verification,
                        schema=evidence.RECORD_VERIFICATION_SCHEMA,
                    ),
                    "review": Command(
                        name="evidence record review",
                        summary="Record reviewed and fixed commits for pre-PR review",
                        help=evidence.RECORD_REVIEW_HELP,
                        run=evidence.run_record_review,
                        schema=evidence.RECORD_REVIEW_SCHEMA,
                    ),
                },
            ),
        },
    ),
    "board": Group(
        name="board",
        summary="Move a GitHub issue's card, or list an iteration, on the Board project",
        trackers="GitHub only. A Jira reference exits 2: use the Jira MCP tool",
        commands={
            "move": Command(
                name="board move",
                summary="Set the card's Status for a stage, and its iteration",
                help=board.MOVE_HELP,
                run=board.run_move,
                schema=board.MOVE_SCHEMA,
            ),
            "iteration": Command(
                name="board iteration",
                summary="List the issues in the current or a named iteration",
                help=iteration.HELP,
                run=iteration.run,
                schema=iteration.SCHEMA,
            ),
        },
    ),
}

# Every command is a member of exactly one topic, and no topic shares a name
# with a command or group; tests/test_sdlc_tools_cli.py checks both.
TOPICS: Topics = {
    topic.name: topic
    for topic in (
        Topic(
            name="config",
            summary="Read and check the repo's SDLC setup and installed assets",
            members=("bindings", "provenance", "inspect", "install-record", "setup audit"),
        ),
        Topic(
            name="changes",
            summary="Check the checkout and map what a change touches",
            members=("repo check", "overlay match", "system-diff"),
        ),
        Topic(
            name="hooks",
            summary="Harness hooks that guard tool calls and add path context",
            members=("hook guard", "hook context", "hook flush"),
        ),
        Topic(
            name="tickets",
            summary="Resolve, read, move and list tickets, and check their scope",
            members=(
                "tracker resolve",
                "ticket read",
                "ticket state",
                "ticket handoff",
                "scope hash",
                "scope marker",
                "board move",
                "board iteration",
            ),
        ),
        Topic(
            name="pull-requests",
            summary="Read a pull request's state, check auto-merge, prune worktrees",
            members=(
                "pr status",
                "pr thread",
                "pr evidence",
                "pr auto-merge check",
                "pr auto-merge ready",
                "evidence record verification",
                "evidence record review",
                "prune-worktrees",
            ),
        ),
        Topic(
            name="sessions",
            summary="Search past agent sessions for this repo, secrets hidden",
            members=("recall search", "recall show"),
        ),
    )
}

EXIT_CODES = """\
Exit codes:
  0  Done: JSON on stdout. A stop for the human is part of the result.
  1  The tool failed: a gh or git error, or no network. Message on stderr.
  2  Wrong call: a bad argument or unsupported tracker. error:/hint: lines.
  3  inspect (error / --strict warning) or pr auto-merge check (refused). JSON."""

HELP_FLAGS = frozenset({"--help", "-h"})


def _top_help(topics: Topics) -> str:
    width = max(len(name) for name in topics)
    rows = "\n".join(f"  {name.ljust(width)}  {topic.summary}" for name, topic in topics.items())
    return (
        "Usage: sdlc-tools <command> [arguments]   (the SDLC skills' mechanical steps)\n"
        "Run `sdlc-tools <topic> --help` to list a topic's commands, and\n"
        "`sdlc-tools <command> --help` for a command's arguments, output and example.\n"
        f"Topics:\n{rows}\n"
        "\n"
        f"{EXIT_CODES}\n"
    )


def _lookup(registry: Registry, member: str) -> Command | None:
    parts = member.split()
    current: Registry = registry
    for index, part in enumerate(parts):
        entry = current.get(part)
        if entry is None:
            return None
        if index == len(parts) - 1:
            return entry if isinstance(entry, Command) else None
        if not isinstance(entry, Group):
            return None
        current = entry.commands
    return None


def _topic_help(topic: Topic, registry: Registry) -> str:
    width = max(len(member) for member in topic.members)
    rows: list[str] = []
    for member in topic.members:
        command = _lookup(registry, member)
        summary = command.summary if command is not None else "(not in this build)"
        rows.append(f"  {member.ljust(width)}  {summary}")
    joined = "\n".join(rows)
    return (
        f"sdlc-tools {topic.name}: {topic.summary}.\n"
        "\n"
        f"Commands:\n{joined}\n"
        "\n"
        "A topic only lists commands: run each by its own name, as\n"
        f"`sdlc-tools {topic.members[0]}`. Run `sdlc-tools <command> --help` for one command.\n"
    )


def _not_a_command(topic: Topic, args: list[str]) -> UsageError:
    asked = " ".join(args)
    matches = [m for m in topic.members if m == asked or m.split()[-1] == args[0]]
    if matches:
        hint = f"did you mean `sdlc-tools {matches[0]}`?"
    else:
        listed = ", ".join(topic.members)
        hint = f"{topic.name} lists: {listed}"
    return UsageError(f"{topic.name} is a help topic, not a command", hint)


def _group_help(group: Group) -> str:
    width = max(len(name) for name in group.commands)
    rows = "\n".join(
        f"  {name.ljust(width)}  {command.summary}" for name, command in group.commands.items()
    )
    return (
        f"sdlc-tools {group.name}: {group.summary}.\n"
        "\n"
        f"Usage:\n  sdlc-tools {group.name} <command> [arguments]\n"
        "\n"
        f"Commands:\n{rows}\n"
        "\n"
        f"Trackers: {group.trackers}\n"
        "\n"
        f"Run `sdlc-tools {group.name} <command> --help` for one command.\n"
    )


def _unknown(prefix: str, name: str, valid: list[str]) -> UsageError:
    full = f"{prefix}{name}"
    close = difflib.get_close_matches(name, valid, n=1, cutoff=0.6)
    listed = ", ".join(f"{prefix}{option}" for option in valid)
    if close:
        hint = f"did you mean `{prefix}{close[0]}`? Valid commands: {listed}"
    else:
        hint = f"valid commands: {listed}"
    return UsageError(f"unknown command: {full}", hint)


def _run_command(command: Command, args: list[str]) -> int:
    # After `--` every argument is a value, so `-- --help` names a path.
    options = args[: args.index("--")] if "--" in args else args
    if HELP_FLAGS.intersection(options):
        sys.stdout.write(command.help)
        return 0
    if "--schema" in options:
        if command.schema is None:
            raise UsageError(
                f"{command.name} has no --schema: it prints text lines, not JSON",
                f"run `sdlc-tools {command.name} --help` for its output format",
            )
        print(json.dumps(command.schema, indent=2))
        return 0
    return command.run(args)


def _dispatch(argv: list[str], registry: Registry, topics: Topics) -> int:
    if not argv or argv[0] in HELP_FLAGS:
        sys.stdout.write(_top_help(topics))
        return 0
    name, rest = argv[0], argv[1:]
    entry = registry.get(name)
    if entry is None and name in topics:
        topic = topics[name]
        if rest and not HELP_FLAGS.intersection(rest):
            raise _not_a_command(topic, rest)
        sys.stdout.write(_topic_help(topic, registry))
        return 0
    if entry is None:
        raise _unknown("", name, [*registry, *topics])
    while isinstance(entry, Group):
        if not rest or rest[0] in HELP_FLAGS:
            sys.stdout.write(_group_help(entry))
            return 0
        next_entry = entry.commands.get(rest[0])
        if next_entry is None:
            raise _unknown(f"{entry.name} ", rest[0], list(entry.commands))
        entry, rest = next_entry, rest[1:]
    return _run_command(entry, rest)


def main(
    argv: list[str] | None = None,
    *,
    registry: Registry = COMMANDS,
    topics: Topics = TOPICS,
) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        return _dispatch(args, registry, topics)
    except UsageError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        print(f"hint: {exc.hint}", file=sys.stderr)
        return 2
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
