"""`sdlc-tools inspect`: what a repo's SDLC setup lacks or got wrong, as JSON findings."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import overlay
from .bindings import POLICY_ROWS, PolicyValueError, parse_policy, read_bindings, repo_root
from .cliargs import parse
from .install_record import INSTALLED_PATH, read_installed
from .paths import inside_repo
from .provenance import UNKNOWN, plugin_version
from .reviewers import AUTOMATED_REVIEWER_ROW, classify_binding

# The rows setup's bindings template defines. A run cannot start without the
# first five; the rest degrade a step when absent.
ERROR_ROWS = (
    "Default branch",
    "Branching model",
    "Code host",
    "Issue tracker",
    "Verification",
)
WARNING_ROWS = (
    "CI provider",
    "Tracker statuses",
    "Stack",
    "Automated reviewer",
    "Automated review blocks merge",
    "Commit convention",
    "Specs and plans",
    "Board",
    "E2E",
    "Product vision",
    "Code conventions",
)
# Files a setup skill installs, flagged when present but not recorded.
KNOWN_ASSETS = (
    ".github/workflows/automated-code-review.yml",
    ".github/workflows/external-review-gate.yml",
    ".github/workflows/external-review-gate-relay.yml",
    ".github/workflows/acceptance-criteria-check.yml",
    ".github/workflows/verification-maintenance.yml",
)
EXIT_ERRORS = 3
_NUMERIC = re.compile(r"[0-9]+(\.[0-9]+)*")


def version_lower(recorded: str, current: str) -> bool:
    """Whether dotted-numeric `recorded` is lower than `current`; False when either is not."""
    if not _NUMERIC.fullmatch(recorded) or not _NUMERIC.fullmatch(current):
        return False
    a = [int(part) for part in recorded.split(".")]
    b = [int(part) for part in current.split(".")]
    width = max(len(a), len(b))
    return a + [0] * (width - len(a)) < b + [0] * (width - len(b))


def _finding(
    severity: str, check: str, path: str | None, line: int | None, message: str
) -> dict[str, object]:
    return {"severity": severity, "check": check, "path": path, "line": line, "message": message}


def _bindings(repo: Path, loaded: overlay.Loaded) -> list[dict[str, object]]:
    bindings = read_bindings(repo)
    if not bindings.found:
        return [
            _finding(
                "error",
                "bindings",
                None,
                None,
                "no `### Dev flow bindings` section in CLAUDE.md or AGENTS.md; "
                "run the setup skill to write one",
            )
        ]
    findings = []
    for severity, labels in (("error", ERROR_ROWS), ("warning", WARNING_ROWS)):
        for label in labels:
            value = bindings.value(label)
            if value is None:
                state = "is absent"
            elif not value.strip():
                state = "is blank"
            elif bindings.is_unknown(label):
                state = "is `unknown`"
            else:
                continue
            findings.append(
                _finding(severity, "bindings", bindings.file, None, f"`{label}` row {state}")
            )
    reviewer_value = bindings.value(AUTOMATED_REVIEWER_ROW)
    if (
        not loaded.review.declared
        and reviewer_value is not None
        and reviewer_value.strip()
        and not bindings.is_unknown(AUTOMATED_REVIEWER_ROW)
        and classify_binding(reviewer_value) == "unrecognised"
    ):
        findings.append(
            _finding(
                "warning",
                "bindings",
                bindings.file,
                None,
                f"`{AUTOMATED_REVIEWER_ROW}` row is {reviewer_value.strip()!r}, which matches "
                "neither the bundled workflow (`claude`, `codex`, `AUTOMATED_REVIEWER=claude`, "
                "`AUTOMATED_REVIEWER=codex`) nor a no-reviewer wording, and "
                f"`{overlay.OVERLAY_PATH}` does not declare `review.reviewers`; `pr status` will not wait for "
                "`Automated Code Review`",
            )
        )
    try:
        bindings.auto_merge()
    except ValueError as exc:
        findings.append(_finding("error", "bindings", bindings.file, None, str(exc)))
    for row in POLICY_ROWS:
        try:
            parse_policy(row, bindings.value(row.label))
        except PolicyValueError as exc:
            findings.append(_finding("error", "bindings", bindings.file, None, str(exc)))
    return findings


def _assets(repo: Path, version: str) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    findings: list[dict[str, object]] = []
    assets: list[dict[str, object]] = []
    installed, problems = read_installed(repo)
    for problem in problems:
        findings.append(_finding("error", "assets", INSTALLED_PATH, None, problem))
    if installed is None:
        return findings, assets
    states = {
        "missing": "is recorded as installed but missing",
        "modified": "differs from the installed copy",
        "outdated": "was installed by an older plugin version",
    }
    for path, entry in sorted(installed.items()):
        file = repo / path
        comparable = bool(_NUMERIC.fullmatch(entry["version"]))
        if not inside_repo(repo, path) or not file.is_file():
            state = "missing"
        elif hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]:
            state = "modified"
        elif not comparable or (version != UNKNOWN and version_lower(entry["version"], version)):
            state = "outdated"
        else:
            state = "current"
        assets.append({"path": path, "recordedVersion": entry["version"], "state": state})
        if state == "current":
            continue
        if comparable:
            message = f"{path} {states[state]} ({entry['version']}, plugin {version})"
        else:
            message = (
                f"{path} has a recorded version that cannot be compared ({entry['version']}); "
                "re-run the skill that installs it"
            )
        findings.append(_finding("warning", "assets", path, None, message))
    for path in KNOWN_ASSETS:
        if path not in installed and (repo / path).is_file():
            assets.append({"path": path, "recordedVersion": None, "state": "unrecorded"})
            findings.append(
                _finding(
                    "warning",
                    "assets",
                    path,
                    None,
                    f"{path} exists but is not in {INSTALLED_PATH}; re-run the skill that "
                    "installs it",
                )
            )
    return findings, assets


def inspect(repo: Path, version: str, *, strict: bool = False) -> dict[str, object]:
    loaded = overlay.load(repo)
    findings = _bindings(repo, loaded)
    for problem in loaded.problems:
        findings.append(
            _finding("error", problem.check, problem.path, problem.line, problem.message)
        )
    for warning in loaded.warnings:
        findings.append(
            _finding("warning", warning.check, warning.path, warning.line, warning.message)
        )
    asset_findings, assets = _assets(repo, version)
    findings.extend(asset_findings)
    failing = ("error", "warning") if strict else ("error",)
    return {
        "ok": not any(finding["severity"] in failing for finding in findings),
        "pluginVersion": version,
        "findings": findings,
        "assets": assets,
    }


HELP = """\
Usage:
  sdlc-tools inspect [--strict] [<repo>]

Check a repo's SDLC setup and list every finding:
  bindings  the Dev flow bindings section. No section, or an absent, blank or
            `unknown` Default branch, Branching model, Code host, Issue
            tracker or Verification row, is an error; any other row of
            setup's template absent, blank or `unknown` is a warning. An
            `Automated reviewer` row whose value matches neither the bundled
            workflow (`claude`, `codex`, `AUTOMATED_REVIEWER=claude`,
            `AUTOMATED_REVIEWER=codex`) nor a no-reviewer wording is a
            warning when `.ai/sdlc/overlay.yaml` does not declare
            `review.reviewers`. An
            `Auto-merge` row with a value other than `off`, `on` or blank is
            an error; absent is fine. So is a `PR state on open` row other
            than `draft` or `ready`, an `In review move` row other than
            `agent` or `workflow`, an `Orchestrator branch` row other than
            `new` or `keep`, and a `Base sync` row other than `first push`
            or `every push`; absent, blank or `unknown` is fine.
  overlay   .ai/sdlc/overlay.yaml against its schema and the YAML subset.
            Unknown keys are warnings unless they are near-misses of an
            allowed key, which stay errors.
  why       each .ai/sdlc/why/<id>.md note's front matter and body.
  links     a brief that does not exist, a why id with no note, and a
            `superseded-by` naming no note.
  assets    each file in .ai/sdlc/installed.json: missing, modified (its
            SHA-256 changed) or outdated (recorded by an older plugin
            version, or with a version that is not dotted numbers), all
            warnings; a known installed workflow that is not
            recorded is `unrecorded`. A malformed installed.json is an error.

Arguments:
  <repo>    A path inside the repository. Default: the current directory.
            The repo is found as `sdlc-tools bindings` finds it.
  --strict  Treat any warning finding as a failure: set `ok` to false and
            exit 3.

Output:
  JSON on stdout:
    ok             true when no finding fails the run (no error, and no
                   warning under --strict)
    pluginVersion  the apptension-sdlc version, as `sdlc-tools provenance`
                   reads it; `unknown` skips the outdated check
    findings       [{severity, check, path, line, message}]: severity is
                   error or warning; path and line are null when unknown
    assets         [{path, recordedVersion, state}]: state is current,
                   outdated, modified, missing or unrecorded

Exit codes:
  0  Printed, with no failing finding. Warnings exit 0 without --strict.
  1  Not used: this command makes no gh or git call.
  2  Wrong call: an unknown option, or more than one <repo>.
  3  Printed, with an error finding, or any warning under --strict.

Example:
  uv run --project "$T" sdlc-tools inspect .
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""

SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "pluginVersion": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"enum": ["error", "warning"]},
                    "check": {"enum": ["bindings", "overlay", "why", "links", "assets"]},
                    "path": {"type": ["string", "null"]},
                    "line": {"type": ["integer", "null"]},
                    "message": {"type": "string"},
                },
                "required": ["severity", "check", "path", "line", "message"],
                "additionalProperties": False,
            },
        },
        "assets": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "recordedVersion": {"type": ["string", "null"]},
                    "state": {"enum": ["current", "outdated", "modified", "missing", "unrecorded"]},
                },
                "required": ["path", "recordedVersion", "state"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["ok", "pluginVersion", "findings", "assets"],
    "additionalProperties": False,
}


def run(args: list[str]) -> int:
    parsed = parse("inspect", args, optional=("repo",), flags=("--strict",))
    start = Path(parsed.positionals[0]).resolve() if parsed.positionals else Path.cwd()
    result = inspect(
        repo_root(start),
        plugin_version(Path(__file__).resolve().parent),
        strict="--strict" in parsed.flags,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else EXIT_ERRORS
