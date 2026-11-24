"""The `sdlc-tools` entry point: dispatch, `--help` and `--schema`.

Each command is a row in `COMMANDS`. A row is a `Command`, run as
`sdlc-tools <command>`, or a `Group` of commands, run as
`sdlc-tools <group> <command>`. Help text is fixed: no colour, no pager and
no width that depends on the terminal, so an agent reads the same text on
every host.
"""

from __future__ import annotations

import difflib
import json
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from . import bindings, board, pr, prune_worktrees, repo_check, scope, ticket, tracker
from .errors import ToolError, UsageError

__all__ = ["COMMANDS", "Command", "Group", "UsageError", "main"]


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
    commands: Mapping[str, Command] = field(default_factory=dict)


Registry = Mapping[str, Command | Group]

COMMANDS: Registry = {
    "prune-worktrees": Command(
        name="prune-worktrees",
        summary="Remove worktrees whose pull requests merged",
        help=prune_worktrees.HELP,
        run=prune_worktrees.run,
    ),
    "bindings": Command(
        name="bindings",
        summary="Read the Dev flow bindings table as JSON",
        help=bindings.HELP,
        run=bindings.run,
        schema=bindings.SCHEMA,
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
        },
    ),
    "board": Group(
        name="board",
        summary="Move a GitHub issue's card on the Board project",
        trackers="GitHub only. A Jira reference exits 2: use the Jira MCP tool",
        commands={
            "move": Command(
                name="board move",
                summary="Set the card's Status for a stage, and its iteration",
                help=board.MOVE_HELP,
                run=board.run_move,
                schema=board.MOVE_SCHEMA,
            ),
        },
    ),
}

EXIT_CODES = """\
Exit codes:
  0  Done. A JSON command prints its result on stdout; a stop for the
     human is part of that result.
  1  The tool failed: a gh or git error, or no network. Message on stderr.
  2  Wrong call: a bad argument or an unsupported tracker. `error:` and
     `hint:` lines on stderr."""

HELP_FLAGS = frozenset({"--help", "-h"})


def _top_help(registry: Registry) -> str:
    width = max(len(name) for name in registry)
    rows = "\n".join(f"  {name.ljust(width)}  {entry.summary}" for name, entry in registry.items())
    return (
        "sdlc-tools: the mechanical steps of the SDLC skills, as tested code.\n"
        "\n"
        "Usage:\n  sdlc-tools <command> [arguments]\n"
        "\n"
        f"Commands:\n{rows}\n"
        "\n"
        f"{EXIT_CODES}\n"
        "\n"
        "Run `sdlc-tools <command> --help` for one command's arguments,\n"
        "output and example.\n"
    )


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
    if HELP_FLAGS.intersection(args):
        sys.stdout.write(command.help)
        return 0
    if "--schema" in args:
        if command.schema is None:
            raise UsageError(
                f"{command.name} has no --schema: it prints text lines, not JSON",
                f"run `sdlc-tools {command.name} --help` for its output format",
            )
        print(json.dumps(command.schema, indent=2))
        return 0
    return command.run(args)


def _dispatch(argv: list[str], registry: Registry) -> int:
    if not argv or argv[0] in HELP_FLAGS:
        sys.stdout.write(_top_help(registry))
        return 0
    name, rest = argv[0], argv[1:]
    entry = registry.get(name)
    if entry is None:
        raise _unknown("", name, list(registry))
    if isinstance(entry, Command):
        return _run_command(entry, rest)
    if not rest or rest[0] in HELP_FLAGS:
        sys.stdout.write(_group_help(entry))
        return 0
    command = entry.commands.get(rest[0])
    if command is None:
        raise _unknown(f"{entry.name} ", rest[0], list(entry.commands))
    return _run_command(command, rest[1:])


def main(argv: list[str] | None = None, *, registry: Registry = COMMANDS) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        return _dispatch(args, registry)
    except UsageError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        print(f"hint: {exc.hint}", file=sys.stderr)
        return 2
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
