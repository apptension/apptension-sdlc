"""`sdlc-tools hook guard|context|flush`: the plugin's opt-in harness hooks.

A harness runs a hook before or after a tool call and passes the call as
JSON on stdin. Each harness has its own shape, so `parse_event` turns it
into one `Event`: what kind of call it is (a shell command, a file edit or
a file read), the command or the paths, and the session. The repo turns
each hook on in `.ai/sdlc/overlay.yaml` under `hooks:`. A hook whose key is
off prints nothing, so an installed plugin changes nothing until the repo
opts in.

- `guard` denies a force-push, `git reset --hard`, an edit to a secrets
  file and a hand-edit to a path the overlay lists under `generated`. An
  edit to a `protected` path goes through, and the agent is told the path
  needs the human's approval.
- `context` gives the agent the brief, why note or conventions file that
  matches a path it reads or edits, once per file per session.
- `flush` hands Antigravity the messages queued since its last model call,
  before the next one, because Antigravity's tool hooks cannot add context.

A hook never stops work by failing: any error prints one warning on stderr
and lets the call through.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import sys
import tempfile
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import overlay
from .bindings import read_bindings
from .cliargs import parse
from .errors import UsageError
from .hook_rules import is_secret, patch_paths, secret_message, shell_violations

HARNESSES = ("claude", "cursor", "antigravity")
CONTEXT_BUDGET = 8000
STATE_DIR_NAME = "sdlc-tools-hooks"
STATE_MAX_AGE = 24 * 60 * 60
_PATH_KEYS = ("file_path", "path", "target_file", "notebook_path")
_CLAUDE_EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
_CURSOR_EDIT_TOOLS = frozenset({"Write", "Edit", "Delete"})


@dataclass
class Event:
    harness: str
    name: str
    # "pre" before the tool runs, "post" after it, "invocation" around a model call.
    phase: str
    # "shell", "edit", "read" or None for a call the hooks do not read.
    kind: str | None = None
    command: str = ""
    paths: list[str] = field(default_factory=list)
    cwd: str | None = None
    session: str | None = None
    roots: list[str] = field(default_factory=list)


# --- reading the harness's input ---------------------------------------------


def _text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return shlex.join(value)
    return ""


def _first_path(values: dict) -> list[str]:
    for key in _PATH_KEYS:
        value = values.get(key)
        if isinstance(value, str) and value:
            return [value]
    return []


def _phase(name: str) -> str:
    lowered = name.lower()
    if lowered in ("preinvocation", "postinvocation"):
        return "invocation"
    if lowered.startswith(("pre", "before")):
        return "pre"
    if lowered.startswith(("post", "after")):
        return "post"
    return "other"


def _claude(data: dict) -> Event:
    """Claude Code's input, which Codex also sends."""
    name = str(data.get("hook_event_name") or "")
    event = Event("claude", name, _phase(name), cwd=data.get("cwd"))
    event.session = data.get("session_id")
    event.roots = [os.environ.get("CLAUDE_PROJECT_DIR", "")]
    tool = data.get("tool_name")
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    if tool == "Bash":
        event.kind, event.command = "shell", _text(tool_input.get("command"))
    elif tool == "apply_patch":
        patch = _text(
            tool_input.get("command") or tool_input.get("patch") or tool_input.get("input")
        )
        event.kind, event.paths = "edit", patch_paths(patch)
    elif tool in _CLAUDE_EDIT_TOOLS:
        event.kind, event.paths = "edit", _first_path(tool_input)
    elif tool == "Read":
        event.kind, event.paths = "read", _first_path(tool_input)
    return event


def _cursor(data: dict) -> Event:
    name = str(data.get("hook_event_name") or "")
    event = Event("cursor", name, _phase(name), cwd=data.get("cwd"))
    event.session = data.get("conversation_id")
    roots = data.get("workspace_roots")
    event.roots = [str(root) for root in roots] if isinstance(roots, list) else []
    event.roots += [
        os.environ.get("CURSOR_PROJECT_DIR", ""),
        os.environ.get("CLAUDE_PROJECT_DIR", ""),
    ]
    if name == "beforeShellExecution":
        event.kind, event.command = "shell", _text(data.get("command"))
    elif name == "beforeReadFile":
        event.kind, event.paths = "read", _first_path(data)
    elif name == "afterFileEdit":
        event.kind, event.paths = "edit", _first_path(data)
    elif name in ("preToolUse", "postToolUse"):
        tool = data.get("tool_name")
        tool_input = data.get("tool_input")
        if not isinstance(tool_input, dict):
            tool_input = {}
        if tool == "Shell":
            event.kind, event.command = "shell", _text(tool_input.get("command"))
        elif tool in _CURSOR_EDIT_TOOLS:
            event.kind, event.paths = "edit", _first_path(tool_input)
        elif tool == "Read":
            event.kind, event.paths = "read", _first_path(tool_input)
    return event


def _antigravity(data: dict) -> Event:
    name = str(data.get("hookEventName") or "")
    event = Event("antigravity", name, _phase(name), cwd=data.get("cwd"))
    event.session = data.get("conversationId")
    roots = data.get("workspacePaths")
    event.roots = [str(root) for root in roots] if isinstance(roots, list) else []
    call = data.get("toolCall")
    if not isinstance(call, dict):
        return event
    args = call.get("args")
    if not isinstance(args, dict):
        args = {}
    tool = call.get("name")
    path = args.get("Path")
    paths = [path] if isinstance(path, str) and path else []
    if tool == "run_command":
        event.kind, event.command = "shell", _text(args.get("CommandLine"))
    elif tool in ("write_file", "edit_file"):
        event.kind, event.paths = "edit", paths
    elif tool == "read_file":
        event.kind, event.paths = "read", paths
    return event


_PARSERS = {"claude": _claude, "cursor": _cursor, "antigravity": _antigravity}


def parse_event(harness: str, data: object) -> Event:
    if not isinstance(data, dict):
        raise TypeError("the hook input is not a JSON object")
    return _PARSERS[harness](data)


# --- the repo ----------------------------------------------------------------


def find_root(event: Event) -> Path | None:
    """The git repository the call works in: the first candidate inside one.

    An absolute path the call names comes first, then the call's `cwd`, so
    a workspace with several roots picks the repository the file is in.
    The hook's own working directory counts only when the call names no
    place at all: a call working outside every repository gets no root.
    """
    named = [str(Path(raw).parent) for raw in event.paths if Path(raw).is_absolute()]
    candidates = [raw for raw in (*named, event.cwd or "", *event.roots) if raw]
    for raw in candidates or [os.getcwd()]:
        start = Path(raw)
        for candidate in (start, *start.parents):
            if (candidate / ".git").exists():
                return candidate
    return None


def repo_paths(event: Event, root: Path) -> list[str]:
    """The event's paths relative to `root`, as written: a path outside it is dropped."""
    base = Path(event.cwd) if event.cwd else root
    result: list[str] = []
    for raw in event.paths:
        path = Path(raw.replace("\\", "/"))
        if not path.is_absolute():
            path = base / path
        rel = os.path.relpath(os.path.normpath(path), os.path.normpath(root))
        rel = PurePosixPath(*Path(rel).parts).as_posix()
        if rel == "." or rel.split("/", 1)[0] == "..":
            continue
        if rel not in result:
            result.append(rel)
    return result


# --- what each hook decides -------------------------------------------------


@dataclass
class Decision:
    deny: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _protected_note(path: str, entry: dict[str, object]) -> str:
    why = f", why note `{entry['why']}`" if entry.get("why") else ""
    return (
        f"`{path}` is a protected path (overlay pattern `{entry['pattern']}`{why}). "
        "Change it only when the approved plan names it or the human approved this edit. "
        "If neither holds, leave the file as it was, or restore it, and ask the human"
    )


def _generated_message(path: str, entry: dict[str, object]) -> str:
    regenerate = entry.get("regenerate")
    how = f" Run `{regenerate}` instead" if regenerate else " Change its source and regenerate it"
    return (
        f"`{path}` is a generated file (overlay pattern `{entry['pattern']}`), and the guard "
        f"blocks hand-edits to it.{how}"
    )


def guard(event: Event, loaded: overlay.Loaded, root: Path) -> Decision:
    decision = Decision()
    if event.kind == "shell" and event.phase == "pre":
        decision.deny.extend(shell_violations(event.command))
        return decision
    if event.kind != "edit":
        return decision
    paths = repo_paths(event, root)
    matched = overlay.match(loaded, paths)
    for entry in matched["protected"]:  # type: ignore[union-attr]
        for path in entry["matched"]:
            decision.notes.append(_protected_note(path, entry))
    if event.phase != "pre":
        return decision
    for path in paths:
        if is_secret(path):
            decision.deny.append(secret_message(path))
    for entry in matched["generated"]:  # type: ignore[union-attr]
        for path in entry["matched"]:
            decision.deny.append(_generated_message(path, entry))
    return decision


# --- context sources -------------------------------------------------------------

_BACKTICKED = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\]\(([^)\s]+)\)")


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _secret_target(root: Path, rel: str) -> bool:
    """Whether `rel`, or the file a symlink there points at, is a secrets file."""
    try:
        resolved = (root / rel).resolve()
    except OSError:
        return True
    return is_secret(rel) or is_secret(resolved.name)


def _inside(root: Path, rel: str) -> bool:
    """Whether `rel` names a file in the repository, symlinks followed.

    A brief, note or conventions row is repository text, so a target that
    resolves outside the repository never reaches the agent's context.
    """
    try:
        return (root / rel).resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def _conventions_files(root: Path) -> list[str]:
    bindings = read_bindings(root)
    value = bindings.value("Code conventions")
    if value is None or bindings.is_unknown("Code conventions"):
        return ["CONVENTIONS.md"] if (root / "CONVENTIONS.md").is_file() else []
    return [item.split("#", 1)[0] for item in _BACKTICKED.findall(value)]


def _table_rows(text: str) -> Iterable[tuple[list[str], str]]:
    """Each row of a `Read when you touch` table: its globs and its file."""
    in_table = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            in_table = False
            continue
        cells = _cells(stripped)
        if not in_table:
            in_table = bool(cells) and cells[0].lower() == "read when you touch"
            continue
        if len(cells) < 2 or set(cells[0]) <= set("-: "):
            continue
        globs = _BACKTICKED.findall(cells[0]) or [part.strip() for part in cells[0].split(",")]
        target = _LINK.findall(cells[1]) or _BACKTICKED.findall(cells[1]) or [cells[1]]
        yield [glob for glob in globs if glob], target[0]


def _touch_match(pattern: str, path: str) -> bool:
    if "/" not in pattern.rstrip("/"):
        return overlay.glob_match(pattern, PurePosixPath(path).name) or overlay.glob_match(
            pattern, path
        )
    return overlay.glob_match(pattern, path)


def _resolve(root: Path, owner: str, target: str) -> str:
    beside = (PurePosixPath(owner).parent / target).as_posix()
    if (root / beside).is_file():
        return os.path.normpath(beside).replace("\\", "/")
    return target.lstrip("./") if target.startswith("./") else target


@dataclass(frozen=True)
class Source:
    file: str
    reason: str
    path: str


def context_sources(loaded: overlay.Loaded, root: Path, paths: list[str]) -> list[Source]:
    sources: list[Source] = []
    if not paths:
        return sources
    matched = overlay.match(loaded, paths)
    for brief in matched["briefs"]:  # type: ignore[union-attr]
        sources.append(
            Source(
                str(brief["brief"]), f"brief for domain `{brief['domain']}`", brief["matched"][0]
            )
        )
    for note in matched["why"]:  # type: ignore[union-attr]
        sources.append(Source(str(note["file"]), f"why note: {note['title']}", note["matched"][0]))
    for owner in _conventions_files(root):
        owner_path = root / owner
        if not _inside(root, owner) or not owner_path.is_file():
            continue
        text = owner_path.read_text(encoding="utf-8", errors="replace")
        for globs, target in _table_rows(text):
            for path in paths:
                hit = next((glob for glob in globs if _touch_match(glob, path)), None)
                if hit is not None:
                    reason = f"{owner}: read when you touch `{hit}`"
                    sources.append(Source(_resolve(root, owner, target), reason, path))
                    break
    unique: dict[str, Source] = {}
    for source in sources:
        if _inside(root, source.file) and not _secret_target(root, source.file):
            unique.setdefault(source.file, source)
    return list(unique.values())


_SEPARATOR = "\n\n---\n\n"
# Room kept for the closing line that names the files left out.
_TAIL_RESERVE = 400


def render_context(root: Path, sources: list[Source], budget: int = CONTEXT_BUDGET) -> str:
    """The sources' text, `budget` characters at most in total."""
    return _render(root, sources, budget)[0]


def _render(root: Path, sources: list[Source], budget: int) -> tuple[str, list[str]]:
    """The rendered text, and the files whose text it holds, whole or cut.

    Every header, pointer and separator counts. A file that no longer fits
    is cut with a pointer to it, then later files get a pointer line, and
    once those stop fitting, one closing line names the rest.
    """
    parts: list[str] = []
    left_out: list[str] = []
    shown: list[str] = []
    used = 0

    def room() -> int:
        return budget - _TAIL_RESERVE - used - (len(_SEPARATOR) if parts else 0)

    def add(piece: str) -> None:
        nonlocal used
        used += len(piece) + (len(_SEPARATOR) if parts else 0)
        parts.append(piece)

    for source in sources:
        head = f"Context for `{source.path}`, {source.reason}: `{source.file}`"
        try:
            text = (root / source.file).read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = None
        pointer = (
            f"{head}\n(the file could not be read; open it before editing)"
            if text is None
            else f"{head}\n(not shown here: read the file before editing)"
        )
        total = len(text or "")

        def marker(n: int, total: int = total, file: str = source.file) -> str:
            return f"\n[cut at {n} of {total} characters; read `{file}` for the rest]"

        # The widest marker: `n` never has more digits than `total`.
        widest = len(marker(total))
        space = room() - len(head) - 2
        if text is not None and space - widest >= 200:
            if len(text) <= space:
                add(f"{head}\n\n{text}")
            else:
                keep = space - widest
                add(f"{head}\n\n{text[:keep]}{marker(keep)}")
            shown.append(source.file)
        elif len(pointer) <= room():
            add(pointer)
        else:
            left_out.append(source.file)
    if left_out:
        tail = "Also matched, not shown: " + ", ".join(f"`{name}`" for name in left_out)
        limit = budget - used - (len(_SEPARATOR) if parts else 0)
        if len(tail) > limit:
            tail = f"{len(left_out)} more matched files, not shown"[: max(limit, 0)]
        if tail:
            add(tail)
    return _SEPARATOR.join(parts), shown


# --- per-session state ----------------------------------------------------------


class State:
    """What one session was already given, and Antigravity's queued messages."""

    def __init__(self, root: Path, session: str | None) -> None:
        owner = str(os.getuid()) if hasattr(os, "getuid") else os.environ.get("USERNAME", "")
        self.directory = Path(tempfile.gettempdir()) / f"{STATE_DIR_NAME}-{owner}"
        self.enabled = bool(session)
        key = hashlib.sha256(f"{root}\0{session}".encode()).hexdigest()[:24]
        self.seen_file = self.directory / f"{key}.seen"
        self.queue_file = self.directory / f"{key}.queue"

    def _private_directory(self) -> bool:
        """Make the state directory, readable by this user only.

        The files hold brief and conventions text, so a directory another
        account owns, or one that cannot be closed, gets no write.
        """
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not hasattr(os, "getuid"):
            return True
        if self.directory.stat().st_uid != os.getuid():
            return False
        self.directory.chmod(0o700)
        return True

    def _write(self, path: Path, text: str, mode: str = "w") -> None:
        flags = os.O_WRONLY | os.O_CREAT | (os.O_APPEND if mode == "a" else os.O_TRUNC)
        try:
            if not self._private_directory():
                return
            with os.fdopen(os.open(path, flags, 0o600), mode, encoding="utf-8") as handle:
                handle.write(text)
        except OSError:
            return
        self._sweep()

    def _sweep(self) -> None:
        cutoff = time.time() - STATE_MAX_AGE
        try:
            for entry in self.directory.iterdir():
                if entry.stat().st_mtime < cutoff:
                    entry.unlink(missing_ok=True)
        except OSError:
            return

    def seen(self) -> set[str]:
        if not self.enabled:
            return set()
        try:
            lines = self.seen_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            return set()
        return {line for line in lines if line}

    def mark(self, files: Iterable[str]) -> None:
        """Record `files` as given. Appending keeps a concurrent call's records."""
        lines = "".join(f"{name}\n" for name in files)
        if self.enabled and lines:
            self._write(self.seen_file, lines, "a")

    def queue(self, message: str) -> None:
        if self.enabled:
            self._write(self.queue_file, json.dumps(message) + "\n", "a")

    def take_queue(self) -> list[str]:
        """The queued messages, claimed so a second flush finds none."""
        if not self.enabled:
            return []
        claimed = self.queue_file.with_suffix(f".{os.getpid()}.taking")
        try:
            os.replace(self.queue_file, claimed)
        except OSError:
            return []
        try:
            lines = claimed.read_text(encoding="utf-8").splitlines()
        finally:
            claimed.unlink(missing_ok=True)
        messages: list[str] = []
        for line in lines:
            try:
                messages.append(str(json.loads(line)))
            except ValueError:
                continue
        return messages


# --- answering the harness ------------------------------------------------------


def _deny(event: Event, reason: str) -> dict[str, object] | None:
    if event.harness == "claude":
        return {
            "hookSpecificOutput": {
                "hookEventName": event.name,
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    if event.harness == "cursor":
        return {"permission": "deny", "user_message": reason, "agent_message": reason}
    return {"decision": "deny", "reason": reason}


def _context(event: Event, text: str, state: State) -> dict[str, object] | None:
    if event.harness == "claude":
        return {"hookSpecificOutput": {"hookEventName": event.name, "additionalContext": text}}
    if event.harness == "cursor":
        # Cursor adds context only after a tool ran.
        return {"additional_context": text} if event.name == "postToolUse" else None
    state.queue(text)
    return None


def run_guard(event: Event, loaded: overlay.Loaded, root: Path) -> dict[str, object] | None:
    if not loaded.hooks.guard:
        return None
    decision = guard(event, loaded, root)
    if decision.deny:
        return _deny(event, "\n".join([*decision.deny, *decision.notes]))
    if decision.notes:
        return _context(event, "\n".join(decision.notes), State(root, event.session))
    return None


def run_context(event: Event, loaded: overlay.Loaded, root: Path) -> dict[str, object] | None:
    if not loaded.hooks.context or event.kind not in ("read", "edit"):
        return None
    if event.harness == "cursor" and event.name != "postToolUse":
        return None
    state = State(root, event.session)
    seen = state.seen()
    sources = [
        source
        for source in context_sources(loaded, root, repo_paths(event, root))
        if source.file not in seen
    ]
    if not sources:
        return None
    text, shown = _render(root, sources, CONTEXT_BUDGET)
    output = _context(event, text, state)
    # A file sent only as a pointer, or left out, stays unseen for a later call.
    state.mark(shown)
    return output


def run_flush(event: Event, root: Path) -> dict[str, object] | None:
    messages = State(root, event.session).take_queue()
    if not messages:
        return None
    text = "\n\n---\n\n".join(messages)
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


_HOOKS = ("guard", "context", "flush")


def handle(
    hook: str, harness: str, raw: str, warn: list[str] | None = None
) -> dict[str, object] | None:
    """The JSON to print for one hook call, or None to print nothing.

    A problem the caller should hear about, such as an overlay with errors,
    goes into `warn`.
    """
    event = parse_event(harness, json.loads(raw) if raw.strip() else {})
    root = find_root(event)
    if root is None:
        return None
    if hook == "flush":
        return run_flush(event, root)
    loaded = overlay.load(root)
    if loaded.problems and warn is not None:
        warn.append(
            f"{overlay.OVERLAY_PATH} has errors, so the hooks may be off; "
            "`sdlc-tools inspect` lists them"
        )
    if hook == "guard":
        return run_guard(event, loaded, root)
    return run_context(event, loaded, root)


_ARGUMENTS = """\
Arguments:
  --harness <name>  claude for Claude Code and Codex, which send the same
                    input; cursor; antigravity.
  --input <file>    Read the tool call from <file> instead of stdin, to try
                    the hook by hand."""

_OUTPUT = """\
Output:
  The harness's own JSON answer on stdout, or nothing when the hook has no
  decision. Nothing lets the call go on as it would without the hook.
  Antigravity needs JSON on every call, so it gets {"decision": "allow"}
  before a tool call and {} otherwise."""

_EXIT = """\
Exit codes:
  0  Every call with a valid --harness. A hook that fails prints one warning
     on stderr and lets the call through, so a broken hook never stops work.
  1  Not used: a failure exits 0, as above.
  2  Wrong call: a bad --harness or an unknown argument. error:/hint: lines."""

_OPT_IN = """\
It acts only when the repo turns it on in .ai/sdlc/overlay.yaml:

  hooks:
    guard: true
    context: true"""

GUARD_HELP = f"""\
Usage:
  sdlc-tools hook guard --harness <name> [--input <file>]

Run as a harness hook before a tool call. Denies `git push` with --force,
-f, --force-with-lease, --force-if-includes, --mirror or a + refspec, and
`git reset --hard`, in a command chain or a `sh -c` string. A command it
cannot parse that far, such as one inside $(...), passes. Denies a file-edit
tool's edit to a secrets file (.env, and .env.* except a name ending in
.example, .sample or .template; *.pem, *.key, *.p12, *.pfx, id_rsa*,
id_ed25519*) and to a path the overlay lists under `generated`. An edit to a
`protected` path goes through, and the agent is told it needs the human's
approval.

{_OPT_IN}

{_ARGUMENTS}

{_OUTPUT}

{_EXIT}

Example:
  uv run --project "$T" sdlc-tools hook guard --harness claude --input in.json
"""

CONTEXT_HELP = f"""\
Usage:
  sdlc-tools hook context --harness <name> [--input <file>]

Run as a harness hook around a file read or edit. Gives the agent the domain
brief, why note or `Read when you touch` file that matches the path, once
per file per session, up to 8,000 characters per call. Antigravity's queued
answers reach it together through `hook flush`, which joins them uncapped.

{_OPT_IN}

{_ARGUMENTS}

{_OUTPUT}

{_EXIT}

Example:
  uv run --project "$T" sdlc-tools hook context --harness claude --input in.json
"""

FLUSH_HELP = f"""\
Usage:
  sdlc-tools hook flush --harness antigravity [--input <file>]

Run as Antigravity's PreInvocation hook. Antigravity's tool hooks cannot add
context, so `hook guard` and `hook context` queue their messages, and this
hands them over before the next model call.

{_ARGUMENTS}

{_OUTPUT}

{_EXIT}

Example:
  uv run --project "$T" sdlc-tools hook flush --harness antigravity --input in
"""


def run(hook: str, args: list[str]) -> int:
    parsed = parse(f"hook {hook}", args, options=("--harness", "--input"))
    harness = parsed.options.get("--harness")
    if harness not in HARNESSES:
        raise UsageError(
            f"--harness must be one of: {', '.join(HARNESSES)}",
            f"run `sdlc-tools hook {hook} --help` for its arguments",
        )
    source = parsed.options.get("--input")
    raw = ""
    try:
        raw = Path(source).read_text(encoding="utf-8") if source else sys.stdin.read()
        warnings: list[str] = []
        output = handle(hook, harness, raw, warnings)
    except Exception as exc:  # noqa: BLE001 - a hook fails open by design
        print(f"sdlc-tools hook {hook}: {exc}; the call goes through unchecked", file=sys.stderr)
        output = None
        warnings = []
    for warning in warnings[:1]:
        print(f"sdlc-tools hook {hook}: {warning}", file=sys.stderr)
    if output is None and harness == "antigravity":
        output = _antigravity_pass(raw)
    if output is not None:
        print(json.dumps(output))
    return 0


def _antigravity_pass(raw: str) -> dict[str, object]:
    """Antigravity's answer that changes nothing: it requires a JSON object on every call.

    `PreToolUse` must carry a decision, and `allow` hands the call to the next
    hook or the default policy. Every other event takes `{}`.
    """
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    name = data.get("hookEventName") if isinstance(data, dict) else None
    return {"decision": "allow"} if name == "PreToolUse" else {}


def run_guard_command(args: list[str]) -> int:
    return run("guard", args)


def run_context_command(args: list[str]) -> int:
    return run("context", args)


def run_flush_command(args: list[str]) -> int:
    return run("flush", args)
