"""The `gh` runner every GitHub command shares: JSON in, `ToolError` on failure."""

from __future__ import annotations

import subprocess
from typing import Any

from . import jsontext
from .errors import ToolError


def gh_try(*args: str) -> subprocess.CompletedProcess[str]:
    """Run gh and hand back the result, failed or not. `ToolError` only when gh is missing.

    Output that is not UTF-8 comes back as a failed call, exit 1, so every
    caller handles it the way it handles any other `gh` failure.
    """
    try:
        return subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise ToolError(
            "gh is not installed. Install the GitHub CLI: https://cli.github.com"
        ) from exc
    except UnicodeDecodeError:
        return subprocess.CompletedProcess(["gh", *args], 1, "", "printed output that is not UTF-8")


def gh_try_exact(*args: str) -> subprocess.CompletedProcess[str]:
    """`gh_try` that keeps every `\\r` in the output, for text where a line break has meaning."""
    try:
        result = subprocess.run(["gh", *args], capture_output=True, check=False)
        return subprocess.CompletedProcess(
            result.args,
            result.returncode,
            result.stdout.decode("utf-8"),
            result.stderr.decode("utf-8", errors="replace"),
        )
    except FileNotFoundError as exc:
        raise ToolError(
            "gh is not installed. Install the GitHub CLI: https://cli.github.com"
        ) from exc
    except UnicodeDecodeError:
        return subprocess.CompletedProcess(["gh", *args], 1, "", "printed output that is not UTF-8")


def gh(*args: str) -> str:
    result = gh_try(*args)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ToolError(f"gh {' '.join(args[:2])} failed: {detail}")
    return result.stdout


def json_type(value: object) -> str:
    """The JSON name of a parsed value's type, for an error line."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, int | float):
        return "a number"
    return {str: "a string", list: "an array"}.get(type(value), "an object")


def gh_json(*args: str) -> dict[str, Any]:
    """gh's output parsed as a JSON object. `ToolError` on any other output."""
    out = gh(*args)
    try:
        data = jsontext.loads(out)
    except ValueError as exc:  # JSONDecodeError, or a number past the digit limit
        raise ToolError(f"gh {' '.join(args[:2])} printed no JSON: {out[:200]}") from exc
    if not isinstance(data, dict):
        raise ToolError(
            f"gh {' '.join(args[:2])} printed {json_type(data)} where a JSON object was expected"
        )
    return data


def graphql(query: str, **variables: str | int | None) -> Any:
    args = ["api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        if value is None:
            continue
        flag = "-F" if isinstance(value, int) else "-f"
        args += [flag, f"{name}={value}"]
    data = gh_json(*args)
    if data.get("errors"):
        raise ToolError(
            f"gh api graphql failed: {data['errors'][0].get('message', data['errors'])}"
        )
    if not isinstance(data.get("data"), dict):
        raise ToolError(
            f"gh api graphql printed {json_type(data.get('data'))} as `data`, "
            "where a JSON object was expected"
        )
    return data["data"]


def auth_token() -> str | None:
    try:
        return gh("auth", "token").strip() or None
    except ToolError:
        return None
