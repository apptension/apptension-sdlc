"""The `gh` runner every GitHub command shares: JSON in, `ToolError` on failure."""

from __future__ import annotations

import json
import subprocess
from typing import Any

from .errors import ToolError


def gh_try(*args: str) -> subprocess.CompletedProcess[str]:
    """Run gh and hand back the result, failed or not. `ToolError` only when gh is missing."""
    try:
        return subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise ToolError(
            "gh is not installed. Install the GitHub CLI: https://cli.github.com"
        ) from exc


def gh(*args: str) -> str:
    result = gh_try(*args)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ToolError(f"gh {' '.join(args[:2])} failed: {detail}")
    return result.stdout


def gh_json(*args: str) -> Any:
    out = gh(*args)
    try:
        return json.loads(out)
    except json.JSONDecodeError as exc:
        raise ToolError(f"gh {' '.join(args[:2])} printed no JSON: {out[:200]}") from exc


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
    return data["data"]


def auth_token() -> str | None:
    try:
        return gh("auth", "token").strip() or None
    except ToolError:
        return None
