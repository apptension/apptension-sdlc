"""Errors every `sdlc-tools` command shares."""

from __future__ import annotations


class UsageError(Exception):
    """A wrong call: printed as `error:` and `hint:` lines, exit 2."""

    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ToolError(Exception):
    """The tool failed: a gh or git error, or no network. Printed on stderr, exit 1."""
