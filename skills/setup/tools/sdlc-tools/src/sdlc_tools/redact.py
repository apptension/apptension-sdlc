"""Hide secrets of known shapes in text before an agent reads it.

A fixed pattern list, no entropy rule: a git SHA or a UUID stays readable.
"""

from __future__ import annotations

import re

PLACEHOLDER = "[secret hidden]"

# One variable reference as a whole value: `$NAME`, `${NAME}` or `${{ ... }}`, ending where
# the value ends. `$literal-secret` is no reference: the value runs on past `$literal`.
_REFERENCE_VALUE = r"\$(?:[A-Za-z_]\w*|\{[A-Za-z_]\w*\}|\{\{[^{}\n]*\}\})(?=[\s@\"'`/]|$)"
# A value that is not already hidden and is not one variable reference.
_VALUE_START = r"(?!\[secret hidden\])(?!" + _REFERENCE_VALUE + r")"

_PEM = re.compile(
    r"-----BEGIN ([A-Z ]*)PRIVATE KEY-----.*?(?:-----END \1PRIVATE KEY-----|\Z)", re.DOTALL
)

_URL_USERINFO = re.compile(
    r"(\b[A-Za-z][A-Za-z0-9+.-]*://[^\s:/@]*:)" + _VALUE_START + r"([^\s@/]+)(?=@)"
)

# An optional quote, which a JSON string inside JSON escapes as `\"`.
_QUOTE = r"\\?[\"']"

# `Authorization`, an optional closing quote, `:` or `=`, an optional opening
# quote, then the scheme word (kept) if any and the value. A quoted value runs to
# its closing quote. Atomic, so a value never backtracks into the scheme word.
_AUTH_HEADER = re.compile(
    r"((?>\bAuthorization(?:" + _QUOTE + r")?[ \t]*[:=][ \t]*(?P<q>" + _QUOTE + r")?"
    r"(?:(?:Bearer|Basic|token)[ \t]+)?))"
    + _VALUE_START
    + r"(?(q)(?:(?!(?P=q))[^\n])+|[^\s\"'`]+)",
    re.IGNORECASE,
)

# A bare `Bearer <value>` hides a token-like value: 8+ chars that are not all
# lowercase letters, so prose such as "a Bearer token" survives.
_BEARER = re.compile(
    r"(\bBearer[ \t]+)" + _VALUE_START + r"(?![a-z]+(?![A-Za-z0-9._~+/=-]))[A-Za-z0-9._~+/=-]{8,}"
)

_TOKENS = re.compile(
    r"(?<![A-Za-z0-9_-])(?:"
    r"gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|sk-(?:ant-)?[A-Za-z0-9_-]{16,}"
    r"|xox[abposr]-[A-Za-z0-9-]{10,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|AIza[0-9A-Za-z_-]{35}"
    r"|glpat-[A-Za-z0-9_-]{20,}"
    r"|npm_[A-Za-z0-9]{36}"
    r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"
    r")"
)

# A strong key anywhere in a name hides any value. A weak key must end the name
# (`GITHUB_TOKEN`, not `token_count`) and hides only a value of 4+ chars.
# `auth(?!or)`: `Authorization` is _AUTH_HEADER's.
_STRONG_KEY = re.compile(
    r"password|passwd|secret|api[_-]?key|access[_-]?key|private[_-]?key", re.IGNORECASE
)
_WEAK_KEY = r"pwd|token|auth(?!or)"
# The shell's working-directory variables hold paths, never credentials.
_SHELL_PATH_KEYS = frozenset({"PWD", "OLDPWD"})
# One variable reference and nothing else: `$NAME`, `${NAME}` or `${{ ... }}`.
_REFERENCE = re.compile(r"\$(?:[A-Za-z_]\w*|\{[A-Za-z_]\w*\}|\{\{[^{}\n]*\}\})")
# Key, optional quote, `=` or `:`, then a quoted value to its closing quote (or
# the line's end) or an unquoted value on the same line, after a scheme word
# (`Bearer`, `Basic`, `token`) that stays visible. _assignment keeps a
# reference, an empty value and a short weak-key value.
_ASSIGNMENT = re.compile(
    r"(?P<key>[\w.-]*(?:" + _STRONG_KEY.pattern + r")[\w.-]*|[\w.-]*(?:" + _WEAK_KEY + r"))"
    r"(?P<sep>(?:" + _QUOTE + r")?[ \t]*[:=][ \t]*)"
    r"(?:(?P<q>" + _QUOTE + r")(?P<quoted>(?:(?!(?P=q))(?:\\.|[^\n]))*)"
    r"|(?P<scheme>(?:Bearer|Basic|token)[ \t]+)?+"
    r"(?P<bare>\$\{\{[^{}\n]*\}\}|(?!\[secret hidden\])[^\s\"'`]*)"
    r"(?P<rest>(?:[ \t]+[^\s\"'`][^\n]*)?))",
    re.IGNORECASE,
)


def _assignment(match: re.Match[str]) -> str:
    quote = match["q"]
    value = match["quoted"] if quote is not None else match["bare"]
    # What follows an unquoted value on its line. Under a strong key written with `:`, as
    # in YAML or prose, the value runs to the line's end: `password: correct horse`.
    # Otherwise, as in a shell `KEY=value cmd`, the rest is other text, read again.
    rest = match["rest"] or ""
    strong = bool(_STRONG_KEY.search(match["key"]))
    if quote is None and strong and ":" in match["sep"] and rest:
        value, rest = value + rest, ""
    kept = _ASSIGNMENT.sub(_assignment, rest)
    if not value or value == PLACEHOLDER or _REFERENCE.fullmatch(value):
        return match[0][: len(match[0]) - len(rest)] + kept
    if match["key"] in _SHELL_PATH_KEYS or (len(value) < 4 and not strong):
        return match[0][: len(match[0]) - len(rest)] + kept
    return match["key"] + match["sep"] + (quote or match["scheme"] or "") + PLACEHOLDER + kept


def _keep_first(match: re.Match[str]) -> str:
    return match.group(1) + PLACEHOLDER


def redact(text: str) -> str:
    """Return `text` with every known secret shape replaced by `[secret hidden]`."""
    text = _PEM.sub(PLACEHOLDER, text)
    text = _URL_USERINFO.sub(_keep_first, text)
    text = _AUTH_HEADER.sub(_keep_first, text)
    text = _BEARER.sub(_keep_first, text)
    text = _TOKENS.sub(PLACEHOLDER, text)
    return _ASSIGNMENT.sub(_assignment, text)
