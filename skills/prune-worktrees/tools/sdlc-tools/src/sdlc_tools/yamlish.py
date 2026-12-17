"""A YAML subset, parsed with the standard library alone.

The overlay and the why notes' front matter are written in it. It covers
block mappings and sequences, sequences of mappings, flow sequences of
scalars, plain and quoted scalars, ints, booleans, null and comments. Every
other construct raises `YamlError` naming its line, so a file never parses
into something its author did not mean. Dates and versions stay strings.

Every mapping is a `Mapping` and every sequence a `Sequence`: a `dict` and a
`list` that also record the 1-based line of the container and of each key
or item, so a schema check can name the line it rejects.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SUBSET = "outside the supported YAML subset"
_INT = re.compile(r"[-+]?[0-9]+")
_TRUE = frozenset({"true", "True", "TRUE"})
_FALSE = frozenset({"false", "False", "FALSE"})
_NULL = frozenset({"null", "Null", "NULL", "~"})
_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "/": "/"}
# The first character of a value that starts a construct the subset lacks.
_UNSUPPORTED_START = {
    "&": "an anchor (&) is " + SUBSET,
    "*": "an alias (*) is " + SUBSET,
    "!": "a tag (!) is " + SUBSET,
    "|": "a block scalar (|) is " + SUBSET,
    ">": "a block scalar (>) is " + SUBSET,
    "{": "a flow mapping ({}) is " + SUBSET,
    "%": "a directive (%) is " + SUBSET,
    "@": "a plain scalar may not start with @",
    "`": "a plain scalar may not start with `",
}


class YamlError(Exception):
    """A line the subset cannot parse: `line` is 1-based."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.message = message


class Mapping(dict):  # type: ignore[type-arg]
    """A parsed mapping: `line` is its first key's line, `lines` each key's."""

    def __init__(self, line: int) -> None:
        super().__init__()
        self.line = line
        self.lines: dict[str, int] = {}


class Sequence(list):  # type: ignore[type-arg]
    """A parsed sequence: `line` is its first item's line, `lines` each item's."""

    def __init__(self, line: int) -> None:
        super().__init__()
        self.line = line
        self.lines: list[int] = []


@dataclass
class _Line:
    number: int
    indent: int
    text: str


def _strip_comment(text: str, number: int) -> str:
    """`text` without a trailing comment. A quote opens only where a scalar starts."""
    quote = ""
    i = 0
    previous = ""  # the last non-space character outside quotes
    while i < len(text):
        ch = text[i]
        if quote == "'":
            if ch == "'":
                if text[i + 1 : i + 2] == "'":
                    i += 2
                    continue
                quote = ""
        elif quote == '"':
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                quote = ""
        elif ch == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip()
        elif ch in "'\"" and (i == 0 or text[i - 1] in " \t[,") and previous in "-:[,":
            quote = ch
        if not ch.isspace() and not quote:
            previous = ch
        i += 1
    if quote:
        raise YamlError(number, f"unterminated {quote} quoted scalar")
    return text.rstrip()


def _lines(text: str, first_line: int) -> list[_Line]:
    lines: list[_Line] = []
    for offset, raw in enumerate(text.replace("\r\n", "\n").split("\n")):
        number = first_line + offset
        stripped = raw.lstrip(" ")
        if stripped.startswith("\t") or ("\t" in raw[: len(raw) - len(stripped)]):
            raise YamlError(number, "a tab in indentation is " + SUBSET + "; indent with spaces")
        if not stripped.strip() or stripped.startswith("#"):
            continue
        if stripped.rstrip() in ("---", "...") or stripped.startswith(("--- ", "... ")):
            raise YamlError(number, "a document marker (multi-document ---/...) is " + SUBSET)
        content = _strip_comment(stripped, number)
        lines.append(_Line(number, len(raw) - len(stripped), content))
    return lines


def _quoted(text: str, number: int) -> tuple[str, str]:
    """The quoted scalar at the start of `text`, and the text after it."""
    quote = text[0]
    out: list[str] = []
    i = 1
    while i < len(text):
        ch = text[i]
        if quote == "'" and ch == "'":
            if text[i + 1 : i + 2] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), text[i + 1 :]
        if quote == '"' and ch == "\\":
            escaped = text[i + 1 : i + 2]
            if escaped not in _ESCAPES:
                raise YamlError(
                    number, f'the escape \\{escaped} is {SUBSET}; use \\" \\\\ \\n or \\t'
                )
            out.append(_ESCAPES[escaped])
            i += 2
            continue
        if quote == '"' and ch == '"':
            return "".join(out), text[i + 1 :]
        out.append(ch)
        i += 1
    raise YamlError(number, f"unterminated {quote} quoted scalar")


def _plain(text: str, number: int) -> object:
    if text[0] in _UNSUPPORTED_START:
        raise YamlError(number, _UNSUPPORTED_START[text[0]])
    if text[0] in "]},":
        raise YamlError(number, f"a plain scalar may not start with {text[0]}")
    if re.search(r":(\s|$)", text):
        raise YamlError(number, "a mapping value on the same line as a key is " + SUBSET)
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    if text in _NULL:
        return None
    if _INT.fullmatch(text):
        return int(text)
    return text


def _scalar(text: str, number: int) -> object:
    """One scalar that is the whole of `text`."""
    if text[0] in "'\"":
        value, rest = _quoted(text, number)
        if rest.strip():
            raise YamlError(number, f"text after the closing quote: {rest.strip()}")
        return value
    return _plain(text, number)


def _flow_sequence(text: str, number: int) -> Sequence:
    result = Sequence(number)
    inner = text[1:]
    item = ""
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch in "'\"" and not item.strip():
            value, rest = _quoted(inner[i:], number)
            rest_stripped = rest.lstrip()
            if not rest_stripped or rest_stripped[0] not in ",]":
                raise YamlError(number, "a flow sequence item must end with , or ]")
            result.append(value)
            result.lines.append(number)
            inner = rest_stripped
            i = 0
            item = ""
            if inner[0] == ",":
                inner = inner[1:]
                continue
            return _close_flow(result, inner, number)
        if ch == "[":
            raise YamlError(number, "a nested flow sequence is " + SUBSET)
        if ch == "{":
            raise YamlError(number, "a flow mapping ({}) is " + SUBSET)
        if ch in ",]":
            stripped = item.strip()
            if stripped:
                result.append(_plain(stripped, number))
                result.lines.append(number)
            elif ch == ",":
                raise YamlError(number, "an empty item in a flow sequence")
            if ch == "]":
                return _close_flow(result, inner[i:], number)
            item = ""
            i += 1
            continue
        item += ch
        i += 1
    raise YamlError(number, "an unterminated flow sequence: a [ needs its ] on the same line")


def _close_flow(result: Sequence, rest: str, number: int) -> Sequence:
    # `rest` starts at the closing bracket.
    if rest[1:].strip():
        raise YamlError(number, f"text after the flow sequence: {rest[1:].strip()}")
    return result


def _inline(text: str, number: int) -> object:
    """A value written on its key's or dash's line."""
    if text.startswith("["):
        return _flow_sequence(text, number)
    return _scalar(text, number)


def _split_key(text: str, number: int) -> tuple[str, str] | None:
    """`(key, rest)` when `text` is a `key: value` entry, else None."""
    if text[0] in "'\"":
        key, rest = _quoted(text, number)
        rest = rest.lstrip()
        if rest == ":" or rest.startswith((": ", ":\t")):
            return key, rest[1:].strip()
        return None
    if text[0] in "[{":
        return None
    match = re.search(r":(\s|$)", text)
    if match is None:
        return None
    key = text[: match.start()].rstrip()
    if not key:
        raise YamlError(number, "an empty key is " + SUBSET)
    if key[0] in _UNSUPPORTED_START or key.startswith("? "):
        raise YamlError(number, f"the key {key!r} is " + SUBSET)
    return key, text[match.end() :].strip()


def _is_item(text: str) -> bool:
    return text == "-" or text.startswith("- ")


class _Parser:
    def __init__(self, lines: list[_Line]) -> None:
        self.lines = lines
        self.i = 0

    def peek(self) -> _Line | None:
        return self.lines[self.i] if self.i < len(self.lines) else None

    def block(self, indent: int) -> object:
        line = self.lines[self.i]
        if _is_item(line.text):
            return self.sequence(indent)
        return self.mapping(indent)

    def nested(self, owner: _Line, indent: int, allow_same_indent_sequence: bool) -> object:
        """The block under an entry or dash whose value is empty, or None."""
        line = self.peek()
        if line is None:
            return None
        if line.indent > indent:
            return self.block(line.indent)
        if allow_same_indent_sequence and line.indent == indent and _is_item(line.text):
            return self.sequence(indent)
        return None

    def mapping(self, indent: int) -> Mapping:
        result = Mapping(self.lines[self.i].number)
        while (line := self.peek()) is not None:
            if line.indent < indent:
                break
            if line.indent > indent:
                raise YamlError(line.number, "inconsistent indentation")
            if _is_item(line.text):
                raise YamlError(line.number, "a sequence item where a mapping key was expected")
            entry = _split_key(line.text, line.number)
            if entry is None:
                raise YamlError(
                    line.number, f"`{line.text}` is not `key: value`, so it is {SUBSET}"
                )
            key, rest = entry
            if key in result:
                raise YamlError(line.number, f"duplicate key `{key}`")
            self.i += 1
            if rest:
                value = _inline(rest, line.number)
                following = self.peek()
                if following is not None and following.indent > indent:
                    raise YamlError(following.number, "inconsistent indentation")
            else:
                value = self.nested(line, indent, allow_same_indent_sequence=True)
            result[key] = value
            result.lines[key] = line.number
        return result

    def sequence(self, indent: int) -> Sequence:
        result = Sequence(self.lines[self.i].number)
        while (line := self.peek()) is not None:
            if line.indent < indent:
                break
            if line.indent > indent:
                raise YamlError(line.number, "inconsistent indentation")
            if not _is_item(line.text):
                raise YamlError(line.number, "a mapping key where a sequence item was expected")
            rest = line.text[1:].lstrip(" ")
            result.lines.append(line.number)
            if not rest:
                self.i += 1
                result.append(self.nested(line, indent, allow_same_indent_sequence=False))
                continue
            column = indent + len(line.text) - len(rest)
            if _is_item(rest) or _split_key(rest, line.number) is not None:
                # A compact block: `- key: v` or `- - v` continues at `column`.
                self.lines[self.i] = _Line(line.number, column, rest)
                result.append(self.block(column))
                continue
            self.i += 1
            result.append(_inline(rest, line.number))
            following = self.peek()
            if following is not None and following.indent > indent:
                raise YamlError(following.number, "inconsistent indentation")
        return result


def parse(text: str, *, first_line: int = 1) -> object:
    """The value `text` holds: a `Mapping`, a `Sequence`, or None when empty.

    `first_line` is the file line `text` starts on, for error lines.
    """
    lines = _lines(text, first_line)
    if not lines:
        return None
    first = lines[0]
    if not _is_item(first.text) and _split_key(first.text, first.number) is None:
        raise YamlError(first.number, f"`{first.text}` is not `key: value`, so it is {SUBSET}")
    parser = _Parser(lines)
    value = parser.block(first.indent)
    leftover = parser.peek()
    if leftover is not None:
        if _is_item(leftover.text) and isinstance(value, Mapping):
            raise YamlError(leftover.number, "a sequence item where a mapping key was expected")
        if isinstance(value, Sequence) and not _is_item(leftover.text):
            raise YamlError(leftover.number, "a mapping key where a sequence item was expected")
        raise YamlError(leftover.number, "inconsistent indentation")
    return value


def split_front_matter(text: str) -> tuple[Mapping, str, int]:
    """`(front matter, body, body's first line)` of a Markdown file.

    The front matter sits between a first line `---` and the next `---`
    line, and must be a mapping. Empty front matter is an empty mapping.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].rstrip() != "---":
        raise YamlError(1, "missing front matter: the first line must be ---")
    for index in range(1, len(lines)):
        if lines[index].rstrip() == "---":
            break
    else:
        raise YamlError(1, "unterminated front matter: no closing --- line")
    value = parse("\n".join(lines[1:index]), first_line=2)
    if value is None:
        value = Mapping(1)
    if not isinstance(value, Mapping):
        raise YamlError(2, "front matter must be a mapping of `key: value` lines")
    return value, "\n".join(lines[index + 1 :]), index + 2
