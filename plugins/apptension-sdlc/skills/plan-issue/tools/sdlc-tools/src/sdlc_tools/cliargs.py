"""A small argument parser: errors become `UsageError`, so every command exits 2 alike."""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import UsageError


@dataclass
class Parsed:
    positionals: list[str] = field(default_factory=list)
    options: dict[str, str] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    # A repeatable option's values, in the order given.
    lists: dict[str, list[str]] = field(default_factory=dict)


def parse(
    command: str,
    args: list[str],
    *,
    required: tuple[str, ...] = (),
    optional: tuple[str, ...] = (),
    options: tuple[str, ...] = (),
    flags: tuple[str, ...] = (),
    repeatable: tuple[str, ...] = (),
    variadic: bool = False,
) -> Parsed:
    """Split `args` into named positionals, `--option <value>` pairs and flags.

    A name in `options` keeps its last value; a name in `repeatable` keeps
    every value, in order, in `Parsed.lists`. With `variadic`, the last name
    in `required` or `optional` takes every further value. A bare `--` ends
    the options: every argument after it is a positional, even one that
    starts with `-`.
    """
    help_hint = f"run `sdlc-tools {command} --help` for its arguments"
    parsed = Parsed()
    values: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            values.extend(args[i + 1 :])
            break
        if arg in options or arg in repeatable:
            if i + 1 >= len(args):
                raise UsageError(f"{command}: {arg} needs a value", help_hint)
            if arg in repeatable:
                parsed.lists.setdefault(arg, []).append(args[i + 1])
            else:
                parsed.options[arg] = args[i + 1]
            i += 2
            continue
        if arg in flags:
            parsed.flags.add(arg)
        elif arg.startswith("-") and arg != "-":
            raise UsageError(f"{command} has no option {arg}", help_hint)
        else:
            values.append(arg)
        i += 1
    names = (*required, *optional)
    if len(values) < len(required):
        missing = " ".join(f"<{name}>" for name in required[len(values) :])
        raise UsageError(f"{command} needs {missing}", help_hint)
    if len(values) > len(names) and not variadic:
        raise UsageError(
            f"{command} takes at most {len(names)} argument(s), got {len(values)}: "
            + " ".join(values),
            help_hint,
        )
    parsed.positionals = values
    return parsed
