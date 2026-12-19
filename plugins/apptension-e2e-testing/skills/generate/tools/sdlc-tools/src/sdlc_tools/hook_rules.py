"""The guard hook's fixed rules: which shell commands and files it refuses.

The rules read text only, with no repository and no harness, so the hook
module stays about input and output. A command is parsed the way a shell
splits it, closely enough for the commands an agent types: a chain on
`;`, `&&`, `||`, `|` or a newline, environment assignments before the
program, and a `sh -c` or `bash -c` string, which is read as a command of
its own. An alias, a script or a Makefile target that runs `git` stays
unseen, which the hooks page says.
"""

from __future__ import annotations

import posixpath
import re
import shlex

_SEPARATORS = frozenset({";", "&&", "||", "|", "&", "|&", "(", ")", ";;"})
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
_WRAPPERS = frozenset({"sudo", "command", "exec", "time", "nohup", "env", "builtin"})
# Each wrapper's options that take their value as the next word. A long
# option written `--user=runner` is one word and needs no entry.
_WRAPPER_VALUE_OPTIONS = {
    "sudo": frozenset(
        {
            "-u",
            "-g",
            "-h",
            "-p",
            "-C",
            "-D",
            "-r",
            "-t",
            "-U",
            "-T",
            "-R",
            "--user",
            "--group",
            "--host",
            "--prompt",
            "--close-from",
            "--chdir",
            "--role",
            "--type",
            "--other-user",
            "--command-timeout",
            "--chroot",
        }
    ),
    "env": frozenset({"-u", "-C", "--unset", "--chdir"}),
    "time": frozenset({"-f", "-o", "--format", "--output"}),
    "exec": frozenset({"-a"}),
}
# Shell keywords that can stand before a command in the same segment.
_KEYWORDS = frozenset({"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}"})
_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh"})
# git options that take their value as the next word.
_GIT_VALUE_OPTIONS = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})
# `--mirror` force-updates every remote ref and deletes the ones missing here.
_FORCE_LONG = ("--force", "--force-with-lease", "--force-if-includes", "--mirror")
_PUSH_VALUE_OPTIONS = frozenset({"-o", "--push-option", "--repo", "--receive-pack", "--exec"})

FORCE_PUSH = (
    "force-push is blocked: rewriting a shared branch's history loses other people's "
    "commits. Merge the base branch in and push normally instead"
)
HARD_RESET = (
    "`git reset --hard` is blocked: it throws away uncommitted work with no way back. "
    "Commit or stash the work first, or use `git reset --soft` / `git restore <path>`"
)

_SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
_ENV_EXAMPLES = frozenset({"example", "sample", "template"})
_SSH_KEY = re.compile(r"id_(rsa|ed25519)")
# Codex's patch parser trims a header line, so an indented header still names a file.
_PATCH_HEADER = re.compile(
    r"^[ \t]*\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", re.MULTILINE
)


def _tokens(command: str) -> list[str]:
    text = command.replace("\r\n", "\n").replace("\\\n", " ").replace("\n", " ; ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()")
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        # Unbalanced quotes: a whitespace split still finds the words.
        return re.sub(r"([;&|()])", r" \1 ", text).split()


def _segments(command: str) -> list[list[str]]:
    segments: list[list[str]] = [[]]
    for token in _tokens(command):
        if token in _SEPARATORS or set(token) <= set(";&|()"):
            segments.append([])
        else:
            segments[-1].append(token)
    return [segment for segment in segments if segment]


def _program(words: list[str]) -> list[str]:
    """`words` without leading environment assignments, keywords and wrappers.

    A wrapper's options are skipped with it, and an option that takes a
    value skips that value too, so `sudo -u runner git` reaches `git`.
    """
    index = 0
    wrapper: str | None = None
    while index < len(words):
        word = words[index]
        name = posixpath.basename(word)
        if wrapper and word.startswith("-") and word != "-":
            index += 2 if word in _WRAPPER_VALUE_OPTIONS.get(wrapper, ()) else 1
        elif name in _WRAPPERS:
            wrapper = name
            index += 1
        elif _ASSIGNMENT.fullmatch(word) or word in _KEYWORDS:
            index += 1
        else:
            break
    return words[index:]


def _shell_string(words: list[str]) -> str | None:
    """The command string of `sh -c '<string>'`, or None."""
    for index, word in enumerate(words[1:], start=1):
        if word.startswith("-") and not word.startswith("--") and "c" in word[1:]:
            return words[index + 1] if index + 1 < len(words) else None
        if not word.startswith("-"):
            return None
    return None


def _git_subcommand(words: list[str]) -> tuple[str, list[str]] | None:
    index = 1
    while index < len(words):
        word = words[index]
        if word in _GIT_VALUE_OPTIONS:
            index += 2
        elif word.startswith("-"):
            index += 1
        else:
            return word, words[index + 1 :]
    return None


def _force_push(args: list[str]) -> bool:
    skip_next = False
    positional_only = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if positional_only or not arg.startswith("-"):
            if arg.startswith("+"):
                return True
            continue
        if arg == "--":
            positional_only = True
        elif arg in _PUSH_VALUE_OPTIONS:
            skip_next = True
        elif arg.startswith("--"):
            if arg.split("=", 1)[0] in _FORCE_LONG:
                return True
        else:
            # A short-option cluster: `-o` takes the rest of the cluster, or the
            # next word, as its value, so an `f` after it is not `--force`.
            for index, letter in enumerate(arg[1:], start=1):
                if letter == "f":
                    return True
                if letter == "o":
                    skip_next = index == len(arg) - 1
                    break
    return False


def _segment_violations(words: list[str], depth: int) -> list[str]:
    words = _program(words)
    if not words:
        return []
    program = posixpath.basename(words[0])
    if program in _SHELLS and depth < 3:
        inner = _shell_string(words)
        return shell_violations(inner, _depth=depth + 1) if inner else []
    if program != "git":
        return []
    parsed = _git_subcommand(words)
    if parsed is None:
        return []
    subcommand, args = parsed
    if subcommand == "push" and _force_push(args):
        return [FORCE_PUSH]
    options = args[: args.index("--")] if "--" in args else args
    if subcommand == "reset" and "--hard" in options:
        return [HARD_RESET]
    return []


def shell_violations(command: str, *, _depth: int = 0) -> list[str]:
    """Why the guard refuses `command`: one message per rule it breaks, or none."""
    found: list[str] = []
    for segment in _segments(command or ""):
        for message in _segment_violations(segment, _depth):
            if message not in found:
                found.append(message)
    return found


def is_secret(path: str) -> bool:
    """Whether the repo-relative `path` names a file that holds secrets."""
    name = posixpath.basename(path)
    if name == ".env":
        return True
    if name.startswith(".env."):
        return name.rsplit(".", 1)[-1] not in _ENV_EXAMPLES
    if name.endswith(_SECRET_SUFFIXES):
        return True
    return bool(_SSH_KEY.match(name)) and not name.endswith(".pub")


def secret_message(path: str) -> str:
    return (
        f"`{path}` looks like a secrets file, and the guard blocks agent edits to it. "
        "Ask the human to change it, or edit the matching `.example` file instead"
    )


def patch_paths(patch: str) -> list[str]:
    """The file paths an `apply_patch` patch adds, updates, deletes or moves to."""
    return [match.group(1) for match in _PATCH_HEADER.finditer(patch or "")]
