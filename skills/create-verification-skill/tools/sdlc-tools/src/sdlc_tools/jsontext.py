"""JSON parsing every `sdlc-tools` reader shares."""

from __future__ import annotations

import json
from typing import Any


def loads(text: str) -> Any:
    """`json.loads`, with every failure raised as `ValueError`.

    `json.loads` raises `JSONDecodeError`, a `ValueError`, on text that is not
    JSON, a plain `ValueError` on a number past Python's digit limit, and
    `RecursionError` on JSON nested too deep for the stack. The last is the
    one a caller's `except ValueError` misses, so it is raised as one here.
    """
    try:
        return json.loads(text)
    except RecursionError as exc:
        raise ValueError("JSON nested too deeply to parse") from exc
