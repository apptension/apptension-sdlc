"""Append-only local evidence receipts stored under `git rev-parse --git-path sdlc/evidence`.

Each recording writes a new immutable JSON file so prior passes and failures stay
auditable and a newer failure on the same commit supersedes an earlier pass.
"""

from __future__ import annotations

import datetime
import json
import os
import secrets
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ToolError, UsageError
from .overlay import EvidenceConfig, EvidenceVerification

SCHEMA_VERSION = 1
RECEIPTS_REL = "sdlc/evidence"
TRACKS = ("micro", "direct", "design")


@dataclass(frozen=True)
class VerificationReceipt:
    file: str
    phase: str | None
    command: str
    argv: tuple[str, ...]
    exit_code: int
    passed: bool
    clean_before: bool
    clean_after: bool
    head_unchanged: bool
    head_sha: str
    tree_sha: str
    base_ref: str | None
    base_sha: str | None
    recorded_at: str

    def as_json(self) -> dict[str, Any]:
        return {
            "schemaVersion": SCHEMA_VERSION,
            "kind": "verification",
            "phase": self.phase,
            "command": self.command,
            "argv": list(self.argv),
            "exitCode": self.exit_code,
            "passed": self.passed,
            "cleanBefore": self.clean_before,
            "cleanAfter": self.clean_after,
            "headUnchanged": self.head_unchanged,
            "headSha": self.head_sha,
            "treeSha": self.tree_sha,
            "baseRef": self.base_ref,
            "baseSha": self.base_sha,
            "recordedAt": self.recorded_at,
        }


@dataclass(frozen=True)
class ReviewReceipt:
    file: str
    reviewer: str
    reviewed_head: str
    fixed_through: str
    open_blockers: int
    track: str | None
    head_sha: str
    base_ref: str | None
    base_sha: str | None
    recorded_at: str

    def as_json(self) -> dict[str, Any]:
        return {
            "schemaVersion": SCHEMA_VERSION,
            "kind": "review",
            "reviewer": self.reviewer,
            "reviewedHead": self.reviewed_head,
            "fixedThrough": self.fixed_through,
            "openBlockers": self.open_blockers,
            "track": self.track,
            "headSha": self.head_sha,
            "baseRef": self.base_ref,
            "baseSha": self.base_sha,
            "recordedAt": self.recorded_at,
        }


@dataclass(frozen=True)
class ReceiptStore:
    verifications: tuple[VerificationReceipt, ...] = ()
    reviews: tuple[ReviewReceipt, ...] = ()
    corrupt: tuple[str, ...] = ()


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", check=False
    )


def _git_ok(repo: Path, *args: str) -> str:
    result = _git(repo, *args)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}"
        raise ToolError(f"git {' '.join(args)} failed: {detail}")
    return result.stdout.strip()


def receipts_dir(repo: Path) -> Path:
    """Worktree-safe directory for immutable evidence receipts."""
    raw = _git_ok(repo, "rev-parse", "--git-path", RECEIPTS_REL)
    path = Path(raw)
    return path if path.is_absolute() else (repo / path).resolve()


def working_tree_clean(repo: Path) -> bool:
    """True when `git status --porcelain=v1 --untracked-files=all` has no entries."""
    result = _git(repo, "status", "--porcelain=v1", "--untracked-files=all")
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit {result.returncode}"
        raise ToolError(f"git status failed: {detail}")
    return not result.stdout.strip()


def resolve_commit(repo: Path, ref: str) -> str:
    """Resolve `ref` to a full 40-char commit SHA or raise UsageError."""
    result = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    if result.returncode != 0:
        raise UsageError(
            f"cannot resolve git commit `{ref}`",
            "pass a valid commit SHA, branch name or remote ref such as origin/main",
        )
    return result.stdout.strip().lower()


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    result = _git(repo, "merge-base", "--is-ancestor", ancestor, descendant)
    return result.returncode == 0


def _now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _write_immutable(directory: Path, kind: str, payload: dict[str, Any]) -> Path:
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ")
    token = secrets.token_hex(4)
    target = directory / f"{stamp}-{os.getpid()}-{token}-{kind}.json"
    tmp = directory / f".tmp-{stamp}-{os.getpid()}-{token}.json"
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, target)
    except OSError as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise ToolError(f"cannot write evidence receipt: {exc}") from None
    return target


def normalize_argv(command_or_argv: str | list[str] | tuple[str, ...]) -> tuple[str, ...]:
    if isinstance(command_or_argv, str):
        try:
            return tuple(shlex.split(command_or_argv))
        except ValueError:
            return (command_or_argv.strip(),)
    return tuple(command_or_argv)


def _validate_verification_command(
    config: EvidenceConfig,
    phase: str | None,
    argv: list[str],
) -> str | None:
    """Validate `(phase, argv)` against `config.verification`, returning canonical phase name."""
    if not argv:
        raise UsageError(
            "evidence record verification requires a command after `--`",
            "pass the verification command after `--`, such as `-- npm test`",
        )
    if not config.declared:
        return phase
    ver: EvidenceVerification = config.verification
    actual = normalize_argv(argv)
    if ver.phases:
        if phase is None:
            names = ", ".join(p.name for p in ver.phases)
            raise UsageError(
                f"evidence.verification declares phases ({names}); pass `--phase <name>`",
                f"run with --phase {ver.phases[0].name} -- {ver.phases[0].command}",
            )
        matched = next((p for p in ver.phases if p.name.lower() == phase.lower()), None)
        if matched is None:
            names = ", ".join(p.name for p in ver.phases)
            raise UsageError(
                f"unknown verification phase `{phase}` (configured: {names})",
                f"pass one of: {names}",
            )
        expected = normalize_argv(matched.command)
        if actual != expected:
            raise UsageError(
                f"command `{shlex.join(argv)}` does not match phase `{matched.name}` (`{matched.command}`)",
                f"run the configured command: -- {matched.command}",
            )
        return matched.name
    if phase is not None:
        raise UsageError(
            f"`--phase {phase}` passed, but evidence.verification declares no phases",
            "omit --phase when evidence.verification uses a single command",
        )
    if ver.command is not None:
        expected = normalize_argv(ver.command)
        if actual != expected:
            raise UsageError(
                f"command `{shlex.join(argv)}` does not match configured verification command (`{ver.command}`)",
                f"run the configured command: -- {ver.command}",
            )
    return None


def verification_summary_line(receipt: VerificationReceipt) -> str:
    label = f"{receipt.command} ({receipt.phase})" if receipt.phase else receipt.command
    base_part = f", base {receipt.base_sha}" if receipt.base_sha else ""
    if receipt.passed:
        status = f"pass ({receipt.head_sha}{base_part})"
    elif not receipt.clean_before or not receipt.clean_after:
        status = f"dirty (exit {receipt.exit_code}, {receipt.head_sha}{base_part})"
    elif not receipt.head_unchanged:
        status = f"head-changed (exit {receipt.exit_code}, {receipt.head_sha}{base_part})"
    else:
        status = f"fail (exit {receipt.exit_code}, {receipt.head_sha}{base_part})"
    return f"`{label}` -> {status}"


def review_summary_line(receipt: ReviewReceipt) -> str:
    base_part = f", base {receipt.base_sha}" if receipt.base_sha else ""
    if receipt.open_blockers > 0:
        detail = (
            f"blocked ({receipt.open_blockers} open blockers, {receipt.reviewed_head}{base_part})"
        )
    elif receipt.fixed_through != receipt.reviewed_head:
        detail = (
            f"fixes-after-review (reviewed {receipt.reviewed_head}, "
            f"fixed through {receipt.fixed_through}{base_part})"
        )
    else:
        detail = f"clean ({receipt.reviewed_head}{base_part})"
    return f"pre-PR review ({receipt.reviewer}) -> {detail}"


def record_verification(
    repo: Path,
    config: EvidenceConfig,
    *,
    argv: list[str],
    phase: str | None = None,
    base_ref: str | None = None,
) -> tuple[VerificationReceipt, Path, str]:
    """Run `argv`, check cleanliness before and after, and write an immutable receipt."""
    canonical_phase = _validate_verification_command(config, phase, argv)
    head_before = _git_ok(repo, "rev-parse", "HEAD").lower()
    tree_before = _git_ok(repo, "rev-parse", "HEAD^{tree}").lower()
    base_sha_before = resolve_commit(repo, base_ref) if base_ref else None
    clean_before = working_tree_clean(repo)

    try:
        proc = subprocess.run(
            argv,
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        raise ToolError(f"cannot run verification command `{argv[0]}`: {exc}") from None
    if proc.stdout:
        sys.stderr.write(proc.stdout)
    if proc.stderr:
        sys.stderr.write(proc.stderr)

    head_after = _git_ok(repo, "rev-parse", "HEAD").lower()
    tree_after = _git_ok(repo, "rev-parse", "HEAD^{tree}").lower()
    base_sha_after = resolve_commit(repo, base_ref) if base_ref else None
    clean_after = working_tree_clean(repo)
    head_unchanged = (
        head_before == head_after
        and tree_before == tree_after
        and base_sha_before == base_sha_after
    )
    passed = proc.returncode == 0 and clean_before and clean_after and head_unchanged
    recorded_at = _now_iso()
    command_str = shlex.join(argv)
    draft = VerificationReceipt(
        file="",
        phase=canonical_phase,
        command=command_str,
        argv=tuple(argv),
        exit_code=proc.returncode,
        passed=passed,
        clean_before=clean_before,
        clean_after=clean_after,
        head_unchanged=head_unchanged,
        head_sha=head_before,
        tree_sha=tree_before,
        base_ref=base_ref,
        base_sha=base_sha_before,
        recorded_at=recorded_at,
    )
    written = _write_immutable(receipts_dir(repo), "verification", draft.as_json())
    receipt = VerificationReceipt(
        file=written.name,
        phase=draft.phase,
        command=draft.command,
        argv=draft.argv,
        exit_code=draft.exit_code,
        passed=draft.passed,
        clean_before=draft.clean_before,
        clean_after=draft.clean_after,
        head_unchanged=draft.head_unchanged,
        head_sha=draft.head_sha,
        tree_sha=draft.tree_sha,
        base_ref=draft.base_ref,
        base_sha=draft.base_sha,
        recorded_at=draft.recorded_at,
    )
    return receipt, written, verification_summary_line(receipt)


def record_review(
    repo: Path,
    *,
    reviewer: str,
    reviewed_head: str | None = None,
    fixed_through: str | None = None,
    open_blockers: int = 0,
    track: str | None = None,
    base_ref: str | None = None,
) -> tuple[ReviewReceipt, Path, str]:
    """Write an immutable pre-PR review receipt with separate reviewed and fixed SHAs."""
    if not reviewer.strip():
        raise UsageError(
            "evidence record review: --reviewer must be a non-empty string",
            "pass the reviewer name, such as --reviewer review-change or --reviewer codex",
        )
    if open_blockers < 0:
        raise UsageError(
            f"evidence record review: --open-blockers must be >= 0, got {open_blockers}",
            "pass 0 when every blocker is fixed, or the count of remaining blockers",
        )
    if track is not None and track not in TRACKS:
        raise UsageError(
            f"evidence record review: --track must be one of {', '.join(TRACKS)}, got `{track}`",
            f"pass --track with one of: {', '.join(TRACKS)}",
        )
    head_sha = _git_ok(repo, "rev-parse", "HEAD").lower()
    reviewed_sha = resolve_commit(repo, reviewed_head) if reviewed_head else head_sha
    fixed_sha = resolve_commit(repo, fixed_through) if fixed_through else head_sha
    if not is_ancestor(repo, reviewed_sha, fixed_sha):
        raise UsageError(
            f"--reviewed-head {reviewed_sha[:12]} is not an ancestor of --fixed-through {fixed_sha[:12]}",
            "record the commit that was reviewed and a fixed-through commit at or after it",
        )
    base_sha = resolve_commit(repo, base_ref) if base_ref else None
    recorded_at = _now_iso()
    draft = ReviewReceipt(
        file="",
        reviewer=reviewer.strip(),
        reviewed_head=reviewed_sha,
        fixed_through=fixed_sha,
        open_blockers=open_blockers,
        track=track,
        head_sha=head_sha,
        base_ref=base_ref,
        base_sha=base_sha,
        recorded_at=recorded_at,
    )
    written = _write_immutable(receipts_dir(repo), "review", draft.as_json())
    receipt = ReviewReceipt(
        file=written.name,
        reviewer=draft.reviewer,
        reviewed_head=draft.reviewed_head,
        fixed_through=draft.fixed_through,
        open_blockers=draft.open_blockers,
        track=draft.track,
        head_sha=draft.head_sha,
        base_ref=draft.base_ref,
        base_sha=draft.base_sha,
        recorded_at=draft.recorded_at,
    )
    return receipt, written, review_summary_line(receipt)


def _parse_verification(name: str, data: dict[str, Any]) -> VerificationReceipt | None:
    try:
        argv_raw = data["argv"]
        if not isinstance(argv_raw, list) or not all(isinstance(x, str) for x in argv_raw):
            return None
        return VerificationReceipt(
            file=name,
            phase=data.get("phase") if isinstance(data.get("phase"), str) else None,
            command=str(data["command"]),
            argv=tuple(argv_raw),
            exit_code=int(data["exitCode"]),
            passed=bool(data["passed"]),
            clean_before=bool(data["cleanBefore"]),
            clean_after=bool(data["cleanAfter"]),
            head_unchanged=bool(data["headUnchanged"]),
            head_sha=str(data["headSha"]).lower(),
            tree_sha=str(data["treeSha"]).lower(),
            base_ref=data.get("baseRef") if isinstance(data.get("baseRef"), str) else None,
            base_sha=data["baseSha"].lower() if isinstance(data.get("baseSha"), str) else None,
            recorded_at=str(data["recordedAt"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _parse_review(name: str, data: dict[str, Any]) -> ReviewReceipt | None:
    try:
        open_blockers = int(data["openBlockers"])
        if open_blockers < 0:
            return None
        return ReviewReceipt(
            file=name,
            reviewer=str(data["reviewer"]),
            reviewed_head=str(data["reviewedHead"]).lower(),
            fixed_through=str(data["fixedThrough"]).lower(),
            open_blockers=open_blockers,
            track=data.get("track") if isinstance(data.get("track"), str) else None,
            head_sha=str(data["headSha"]).lower(),
            base_ref=data.get("baseRef") if isinstance(data.get("baseRef"), str) else None,
            base_sha=data["baseSha"].lower() if isinstance(data.get("baseSha"), str) else None,
            recorded_at=str(data["recordedAt"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def load_receipts(repo: Path) -> ReceiptStore:
    """Read every immutable receipt chronologically from `git-path sdlc/evidence`."""
    directory = receipts_dir(repo)
    if not directory.is_dir():
        return ReceiptStore()
    verifications: list[VerificationReceipt] = []
    reviews: list[ReviewReceipt] = []
    corrupt: list[str] = []
    for path in sorted(directory.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            corrupt.append(path.name)
            continue
        if not isinstance(raw, dict):
            corrupt.append(path.name)
            continue
        kind = raw.get("kind")
        if kind == "verification":
            parsed = _parse_verification(path.name, raw)
            if parsed is None:
                corrupt.append(path.name)
            else:
                verifications.append(parsed)
        elif kind == "review":
            parsed_rev = _parse_review(path.name, raw)
            if parsed_rev is None:
                corrupt.append(path.name)
            else:
                reviews.append(parsed_rev)
        else:
            corrupt.append(path.name)
    return ReceiptStore(
        verifications=tuple(verifications),
        reviews=tuple(reviews),
        corrupt=tuple(corrupt),
    )
