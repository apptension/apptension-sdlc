"""`sdlc-tools pr evidence` and `sdlc-tools evidence record`: per-head verification and review proof.

Separates pure evaluation (`evaluate(policy, snapshot)`) from I/O collectors
(`collect_local`, `collect_github`) so local checks, CI runs and offline replays
share identical logic.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import overlay, pr, pr_body
from .bindings import repo_root
from .cliargs import parse
from .errors import ToolError, UsageError
from .evidence_receipts import (
    SCHEMA_VERSION,
    TRACKS,
    ReceiptStore,
    ReviewReceipt,
    VerificationReceipt,
    load_receipts,
    normalize_argv,
    record_review,
    record_verification,
    resolve_commit,
    working_tree_clean,
)
from .github import graphql
from .sanitize import REPORT_SCHEMA, Fence

EXIT_UNMET = 3
GATES = ("publish", "merge")
DEFAULT_GATE = "publish"
_DEFERRED_REASON = "blocks merge only; not required to publish"

_FIXES_AFTER_REVIEW = re.compile(
    r"fixes-after-review\b.*?\breviewed\s+([0-9a-fA-F]{7,40})\b.*?\bfixed\s+through\s+([0-9a-fA-F]{7,40})\b",
    re.IGNORECASE,
)
_BLOCKED_REVIEW_LINE = re.compile(r"\bblocked\b", re.IGNORECASE)
_RESULT_SEP = re.compile(r"(?:->|→)")
_FAIL_RESULT = re.compile(
    r"\b(?:fail|failed)\s*\(\s*exit\b"
    r"|^\s*(?:fail|failed|error)\b"
    r"|:\s*(?:fail|failed|error)\b"
    r"|\b[1-9]\d*\s+failed\b"
    r"|\b(?:failed|error)\s*\(",
    re.IGNORECASE,
)
_PASS_LINE = re.compile(
    r"\b(?:pass|passed|ok|green|clean|succeeded|exit\s*0)\b|\b0\s+failed\b|\b\d+\s+passed\b",
    re.IGNORECASE,
)
_CLEAN_REVIEW_LINE = re.compile(
    r"\b(?:clean|pass|passed|approved|ok|lgtm|no\s+blockers|0\s+open\s+blockers)\b",
    re.IGNORECASE,
)
# A `<step> → pending on <sha>` line: the step has not run on that commit yet.
_PENDING_RESULT = re.compile(r"^\s*pending\b", re.IGNORECASE)
_BASE_SHA = re.compile(r"\bbase\s+([0-9a-fA-F]{7,40})\b", re.IGNORECASE)
_CMD_KEY = re.compile(r"`([^`]+)`")

# The review entry is the `pre-PR review (<reviewer>) -> ...` line that
# `evidence record review` prints. A verification command that names review,
# such as `npm run code-review`, is a verification line, not the review entry.
_REVIEW_ENTRY_PREFIX = "pre-pr review"


def _is_review_entry(line: str) -> bool:
    return line.lstrip(" -*\t").lower().startswith(_REVIEW_ENTRY_PREFIX)


_PR_EVIDENCE_QUERY = """\
query($owner: String!, $repo: String!, $number: Int!, $commitsCursor: String, $labelsCursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      number
      url
      state
      headRefOid
      baseRefName
      baseRefOid
      author { login }
      body
      labels(first: 100, after: $labelsCursor) {
        pageInfo { hasNextPage endCursor }
        nodes { name }
      }
      commits(first: 100, after: $commitsCursor) {
        pageInfo { hasNextPage endCursor }
        nodes { commit { oid } }
      }
    }
  }
}
"""


@dataclass(frozen=True)
class EvidenceSnapshot:
    """All facts `evaluate` needs, with no I/O inside evaluation."""

    mode: str  # "local" | "pr"
    head_sha: str
    tree_sha: str | None = None
    base_ref: str = "main"
    base_sha: str | None = None
    policy_commit: str | None = None
    repo_slug: str | None = None
    pr_number: int | None = None
    pr_url: str | None = None
    author: str | None = None
    track: str | None = None
    working_tree_clean: bool | None = None
    base_merged: bool | None = None
    body: str | None = None
    # None means label read failed (fails closed when block_label is configured).
    labels: tuple[str, ...] | None = ()
    pr_commits: tuple[str, ...] = ()
    receipts: ReceiptStore = field(default_factory=ReceiptStore)
    commit_relation: Callable[[str, str], str] = field(
        default=lambda a, b: "same" if a == b else "unknown"
    )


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


def _commit_exists(repo: Path, sha: str) -> bool:
    return _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


def _is_clean_base_merge(repo: Path, line: str, base_sha: str) -> str:
    """Return `'clean'`, `'code'`, or `'unknown'` for one `rev-list --parents` line."""
    parts = line.split()
    if len(parts) != 3:
        return "code"
    commit_sha, parent1, parent2 = parts[0], parts[1], parts[2]
    if _git(repo, "merge-base", "--is-ancestor", parent2, base_sha).returncode != 0:
        return "code"
    merged = _git(repo, "merge-tree", "--write-tree", parent1, parent2)
    if merged.returncode != 0:
        return "code"
    expected_tree = merged.stdout.splitlines()[0].strip().lower() if merged.stdout.strip() else ""
    actual_tree = _git(repo, "rev-parse", f"{commit_sha}^{{tree}}")
    if actual_tree.returncode != 0:
        return "unknown"
    return "clean" if expected_tree == actual_tree.stdout.strip().lower() else "code"


def classify_commits_since(repo: Path, from_sha: str, to_sha: str, base_sha: str | None) -> str:
    """Classify commits in `from_sha..to_sha`.

    Returns:
      - `"same"` when `from_sha == to_sha`.
      - `"base_merge_only"` only when every commit on the first-parent spine is a two-parent
        merge whose second parent is an ancestor of `base_sha` AND whose tree equals
        `git merge-tree --write-tree P1 P2` (no conflict edits or hidden changes).
      - `"code_commits"` when any commit introduces code edits or `from_sha` is not on the
        first-parent spine of `to_sha`.
      - `"unknown"` when local git history is missing any required commit object.
    """
    src = from_sha.lower()
    dst = to_sha.lower()
    if src == dst:
        return "same"
    if not _commit_exists(repo, src) or not _commit_exists(repo, dst):
        return "unknown"
    if _git(repo, "merge-base", "--is-ancestor", src, dst).returncode != 0:
        return "code_commits"
    rev_list = _git(repo, "rev-list", "--first-parent", "--parents", f"{src}..{dst}")
    if rev_list.returncode != 0:
        return "unknown"
    lines = [line.strip() for line in rev_list.stdout.splitlines() if line.strip()]
    if not lines:
        return "same"
    if lines[-1].split()[1:2] != [src]:
        return "code_commits"
    if base_sha is None or not _commit_exists(repo, base_sha):
        return "code_commits" if any(len(line.split()) != 3 for line in lines) else "unknown"
    for line in lines:
        verdict = _is_clean_base_merge(repo, line, base_sha)
        if verdict != "clean":
            return "unknown" if verdict == "unknown" else "code_commits"
    return "base_merge_only"


def _match_phase(
    receipt: VerificationReceipt, phase: overlay.EvidencePhase | None, single_cmd: str | None
) -> bool:
    if phase is not None:
        if (receipt.phase or "").lower() != phase.name.lower():
            return False
        return normalize_argv(receipt.argv) == normalize_argv(phase.command)
    if single_cmd is not None:
        return receipt.phase is None and normalize_argv(receipt.argv) == normalize_argv(single_cmd)
    return True


def _same_base(receipt_base: str | None, target_base: str | None) -> bool:
    if target_base is None:
        return True
    if receipt_base is None:
        return False
    return receipt_base.lower() == target_base.lower()


def _line_base_state(line: str, base_sha: str | None) -> str:
    """Return `'pass'`, `'base_unbound'`, or `'base_moved'` for a body line."""
    if base_sha is None:
        return "pass"
    match = _BASE_SHA.search(line)
    if match is None:
        return "base_unbound"
    return "pass" if base_sha.lower().startswith(match.group(1).lower()) else "base_moved"


def _result_text(line: str) -> str:
    """Return the result portion of a verification/review bullet, excluding command text."""
    parts = _RESULT_SEP.split(line)
    if len(parts) > 1:
        return parts[-1]
    return _CMD_KEY.sub("", line)


def _line_verdict(line: str) -> str | None:
    if pr_body.has_dirty_marker([line]):
        return "dirty"
    result = _result_text(line)
    if _PENDING_RESULT.search(result):
        return "pending"
    if _FAIL_RESULT.search(result):
        return "fail"
    if _PASS_LINE.search(result):
        return "pass"
    return None


def _required_at(blocks: str, gate: str) -> bool:
    """True when a step that blocks `blocks` must pass at `gate`."""
    return gate == "merge" or blocks == "publish"


def _defer_item(item: dict[str, Any]) -> dict[str, Any]:
    """Recast an item the gate does not require, so it can never fail the gate.

    A passing or warning result keeps its real state. A blocked result keeps its
    state as a warning. Anything else (missing, stale, unknown) becomes pending.
    """
    out = {**item, "gate": "merge"}
    if item["severity"] != "error":
        return out
    if item["state"] == "blocked":
        out["severity"] = "warning"
        out["reason"] = f"{_DEFERRED_REASON}, but {item['reason']}"
        return out
    out.pop("stalenessKind", None)
    out.update(state="pending", severity="ok", reason=f"{_DEFERRED_REASON} ({item['reason']})")
    return out


def _phase_entry(result: dict[str, Any], phase: overlay.EvidencePhase, gate: str) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "name": result["phase"],
        "state": result["state"],
        "observedSha": result["sha"],
        "blocks": phase.blocks,
        "after": phase.after,
    }
    if not _required_at(phase.blocks, gate):
        entry["gate"] = "merge"
        if result["state"] not in ("current", "blocked"):
            entry["state"] = "pending"
    return entry


def _deferred_phases_item(
    deferred: list[dict[str, Any]], source: Callable[[dict[str, Any]], str], trust: str
) -> dict[str, Any]:
    """Verification item when the gate requires none of the phases."""
    blocked = [r for r in deferred if r["state"] == "blocked"]
    if blocked:
        state, observed = "blocked", blocked[0]["sha"]
    elif all(r["state"] == "current" for r in deferred):
        state, observed = "current", deferred[0]["sha"]
    else:
        state, observed = "pending", None
    reasons = "; ".join(r["reason"] for r in deferred)
    return {
        "id": "verification",
        "state": state,
        "severity": "warning" if blocked else "ok",
        "trust": trust,
        "observedSha": observed,
        "source": source((blocked or deferred)[0]),
        "reason": f"{_DEFERRED_REASON} ({reasons})",
        "gate": "merge",
    }


def _aggregate_phases(
    results: list[dict[str, Any]],
    phases: list[overlay.EvidencePhase | None],
    gate: str,
    *,
    trust: str,
    head_sha: str,
    source: Callable[[dict[str, Any]], str],
) -> dict[str, Any]:
    """Fold per-phase results into one `verification` item for `gate`.

    Only phases the gate requires decide the state: blocked > unknown > stale >
    missing > current. A failed phase the gate does not require turns a passing
    item into a warning; one that has not run is listed as pending.
    """
    pairs = list(zip(results, phases, strict=True))
    required = [r for r, p in pairs if p is None or _required_at(p.blocks, gate)]
    deferred = [r for r, p in pairs if p is not None and not _required_at(p.blocks, gate)]
    summary = [_phase_entry(r, p, gate) for r, p in pairs if p is not None] or None
    item = _required_phases_item(required, trust=trust, head_sha=head_sha, source=source)
    if item is None:
        item = _deferred_phases_item(deferred, source, trust)
    else:
        blocked = [r for r in deferred if r["state"] == "blocked"]
        if blocked and item["severity"] == "ok":
            item["severity"] = "warning"
            item["reason"] += "; " + "; ".join(
                f"{_DEFERRED_REASON}, but {r['reason']}" for r in blocked
            )
    if summary is not None:
        item["phases"] = summary
    return item


def _required_phases_item(
    required: list[dict[str, Any]],
    *,
    trust: str,
    head_sha: str,
    source: Callable[[dict[str, Any]], str],
) -> dict[str, Any] | None:
    if not required:
        return None
    for priority in ("blocked", "unknown", "stale", "missing"):
        hits = [r for r in required if r["state"] == priority]
        if not hits:
            continue
        first = hits[0]
        item: dict[str, Any] = {
            "id": "verification",
            "state": priority,
            "severity": "error",
            "trust": trust,
            "observedSha": first["sha"],
            "source": source(first),
            "reason": "; ".join(h["reason"] for h in hits),
        }
        if priority == "stale" and "stalenessKind" in first:
            item["stalenessKind"] = first["stalenessKind"]
        return item
    return {
        "id": "verification",
        "state": "current",
        "severity": "ok",
        "trust": trust,
        "observedSha": head_sha,
        "source": source(required[-1]),
        "reason": "; ".join(r["reason"] for r in required),
    }


def _verification_failure_reason(latest: VerificationReceipt) -> str:
    if not latest.clean_before or not latest.clean_after:
        return "dirty working tree during run"
    if not latest.head_unchanged:
        return "HEAD or base changed during run"
    return f"exited {latest.exit_code}"


def _eval_single_phase(
    phase: overlay.EvidencePhase | None,
    single_cmd: str | None,
    snapshot: EvidenceSnapshot,
) -> dict[str, Any]:
    label = phase.name if phase is not None else "default"
    matching = [r for r in snapshot.receipts.verifications if _match_phase(r, phase, single_cmd)]
    on_head = [
        r
        for r in matching
        if r.head_sha == snapshot.head_sha and _same_base(r.base_sha, snapshot.base_sha)
    ]
    if on_head:
        latest = on_head[-1]
        if latest.passed:
            return {
                "phase": label,
                "state": "current",
                "sha": latest.head_sha,
                "source": f"receipt:{latest.file}",
                "reason": f"`{latest.command}` passed on {latest.head_sha[:12]}",
            }
        why = _verification_failure_reason(latest)
        return {
            "phase": label,
            "state": "blocked",
            "sha": latest.head_sha,
            "source": f"receipt:{latest.file}",
            "reason": f"`{latest.command}` failed on {latest.head_sha[:12]} ({why})",
        }

    passing_older = [r for r in matching if r.passed]
    if passing_older:
        latest_pass = passing_older[-1]
        rel = snapshot.commit_relation(latest_pass.head_sha, snapshot.head_sha)
        if rel == "same" and not _same_base(latest_pass.base_sha, snapshot.base_sha):
            rel = "base_unbound" if latest_pass.base_sha is None else "base_moved"
        prefix = f"phase `{label}` last passed" if phase is not None else "last passed"
        return {
            "phase": label,
            "state": "unknown" if rel == "unknown" else "stale",
            "stalenessKind": rel,
            "sha": latest_pass.head_sha,
            "source": f"receipt:{latest_pass.file}",
            "reason": f"{prefix} on {latest_pass.head_sha[:12]} ({rel})",
        }
    return {
        "phase": label,
        "state": "missing",
        "sha": None,
        "source": "receipt:none",
        "reason": (
            f"no passing verification receipt for phase `{label}`"
            if phase is not None
            else "no passing verification receipt recorded"
        ),
    }


def _eval_local_verification(
    policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot, gate: str = DEFAULT_GATE
) -> dict[str, Any]:
    if snapshot.working_tree_clean is False:
        return {
            "id": "verification",
            "state": "stale",
            "severity": "error",
            "trust": "local-receipt",
            "observedSha": snapshot.head_sha,
            "source": "git:status",
            "stalenessKind": "dirty_tree",
            "reason": "working tree has uncommitted changes",
        }
    if snapshot.receipts.corrupt:
        return {
            "id": "verification",
            "state": "unknown",
            "severity": "error",
            "trust": "local-receipt",
            "observedSha": None,
            "source": "receipt:sdlc/evidence",
            "reason": f"corrupt receipt file(s): {', '.join(snapshot.receipts.corrupt)}",
        }
    ver = policy.verification
    phases: list[overlay.EvidencePhase | None] = list(ver.phases) if ver.phases else [None]
    single_cmd = ver.command if not ver.phases else None
    phase_results = [_eval_single_phase(phase, single_cmd, snapshot) for phase in phases]
    return _aggregate_phases(
        phase_results,
        phases,
        gate,
        trust="local-receipt",
        head_sha=snapshot.head_sha,
        source=lambda r: r["source"],
    )


def _match_pr_sha(token: str, head_sha: str, pr_commits: tuple[str, ...]) -> str | None:
    """Resolve a 7-40 hex token to `head_sha` or a unique PR commit SHA."""
    low = token.lower()
    candidates = list(dict.fromkeys([*pr_commits, head_sha]))
    matches = [c for c in candidates if c.startswith(low)]
    if len(matches) == 1:
        return matches[0]
    if head_sha in matches and len(low) == len(head_sha):
        return head_sha
    return None


def _resolve_unique_shas(tokens: list[str], snapshot: EvidenceSnapshot) -> list[str]:
    matched: list[str] = []
    for tok in tokens:
        resolved = _match_pr_sha(tok, snapshot.head_sha, snapshot.pr_commits)
        if resolved is not None and resolved not in matched:
            matched.append(resolved)
    return matched


def _stale_pr_item(
    item_id: str,
    heading: str,
    observed_sha: str,
    rel: str,
    *,
    warn_on_base_merge: bool,
    label: str,
) -> dict[str, Any]:
    if rel == "unknown":
        return {
            "id": item_id,
            "state": "unknown",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": observed_sha,
            "source": f"body:{heading}",
            "reason": f"{label} {observed_sha[:12]}; commit ancestry is unavailable",
        }
    severity = "warning" if (warn_on_base_merge and rel == "base_merge_only") else "error"
    return {
        "id": item_id,
        "state": "stale",
        "severity": severity,
        "trust": "self-reported",
        "observedSha": observed_sha,
        "stalenessKind": rel,
        "source": f"body:{heading}",
        "reason": f"{label} {observed_sha[:12]} ({rel})",
    }


def _head_verification_states(ver_lines: list[str], snapshot: EvidenceSnapshot) -> dict[str, str]:
    """Latest verdict per command key for lines mentioning HEAD."""
    states: dict[str, str] = {}
    for line in ver_lines:
        shas = _resolve_unique_shas(pr_body.extract_shas([line], reject_dirty=False), snapshot)
        if snapshot.head_sha not in shas:
            continue
        verdict = _line_verdict(line)
        if verdict is None:
            continue
        cmd_match = _CMD_KEY.search(line)
        key = cmd_match.group(1).strip().lower() if cmd_match else ""
        if verdict == "pass":
            states[key] = _line_base_state(line, snapshot.base_sha)
        else:
            states[key] = verdict
    return states


def _match_pr_phase_line(line: str, phase: overlay.EvidencePhase) -> bool:
    cmd_match = _CMD_KEY.search(line)
    if cmd_match is None:
        return False
    raw = cmd_match.group(1).strip()
    suffix = f"({phase.name.lower()})"
    if raw.lower().endswith(suffix):
        prefix = raw[: -len(suffix)].strip()
        if not prefix or normalize_argv(prefix) == normalize_argv(phase.command):
            return True
    return normalize_argv(raw) == normalize_argv(phase.command)


def _latest_pr_phase_head(phase_lines: list[str], snapshot: EvidenceSnapshot) -> str | None:
    latest: str | None = None
    for line in phase_lines:
        shas = _resolve_unique_shas(pr_body.extract_shas([line], reject_dirty=False), snapshot)
        if snapshot.head_sha not in shas:
            continue
        verdict = _line_verdict(line)
        if verdict is None:
            continue
        latest = _line_base_state(line, snapshot.base_sha) if verdict == "pass" else verdict
    return latest


def _eval_pr_single_phase(
    phase: overlay.EvidencePhase, ver_lines: list[str], heading: str, snapshot: EvidenceSnapshot
) -> dict[str, Any]:
    phase_lines = [line for line in ver_lines if _match_pr_phase_line(line, phase)]
    latest_head = _latest_pr_phase_head(phase_lines, snapshot)
    if latest_head == "pass":
        return {
            "phase": phase.name,
            "state": "current",
            "sha": snapshot.head_sha,
            "reason": f"phase `{phase.name}` passed on {snapshot.head_sha[:12]}",
        }
    if latest_head == "fail":
        return {
            "phase": phase.name,
            "state": "blocked",
            "sha": snapshot.head_sha,
            "reason": f"phase `{phase.name}` failed on {snapshot.head_sha[:12]}",
        }
    if latest_head in ("base_moved", "base_unbound"):
        return {
            "phase": phase.name,
            "state": "stale",
            "stalenessKind": latest_head,
            "sha": snapshot.head_sha,
            "reason": f"phase `{phase.name}` on {snapshot.head_sha[:12]} ({latest_head})",
        }
    if latest_head == "dirty":
        return {
            "phase": phase.name,
            "state": "missing",
            "sha": snapshot.head_sha,
            "reason": f"phase `{phase.name}` on {snapshot.head_sha[:12]} had uncommitted changes",
        }
    if latest_head == "pending":
        return {
            "phase": phase.name,
            "state": "missing",
            "sha": None,
            "reason": f"phase `{phase.name}` is pending on {snapshot.head_sha[:12]}",
        }
    passing_older = [line for line in phase_lines if _line_verdict(line) == "pass"]
    matched = _resolve_unique_shas(pr_body.extract_shas(passing_older, reject_dirty=True), snapshot)
    if matched:
        order = {sha: idx for idx, sha in enumerate(snapshot.pr_commits)}
        newest = max(matched, key=lambda s: order.get(s, -1))
        rel = snapshot.commit_relation(newest, snapshot.head_sha)
        return {
            "phase": phase.name,
            "state": "unknown" if rel == "unknown" else "stale",
            "stalenessKind": rel,
            "sha": newest,
            "reason": f"phase `{phase.name}` names older commit {newest[:12]} ({rel})",
        }
    return {
        "phase": phase.name,
        "state": "missing",
        "sha": None,
        "reason": f"`{heading}` has no passing HEAD entry for phase `{phase.name}`",
    }


def _eval_pr_verification_phases(
    phases: tuple[overlay.EvidencePhase, ...],
    ver_lines: list[str],
    heading: str,
    snapshot: EvidenceSnapshot,
    gate: str = DEFAULT_GATE,
) -> dict[str, Any]:
    results = [_eval_pr_single_phase(p, ver_lines, heading, snapshot) for p in phases]
    return _aggregate_phases(
        results,
        list(phases),
        gate,
        trust="self-reported",
        head_sha=snapshot.head_sha,
        source=lambda _r: f"body:{heading}",
    )


def _eval_pr_verification_head(
    ver_lines: list[str], heading: str, snapshot: EvidenceSnapshot
) -> dict[str, Any] | None:
    states = _head_verification_states(ver_lines, snapshot)
    values = set(states.values())
    if "fail" in values:
        return {
            "id": "verification",
            "state": "blocked",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": snapshot.head_sha,
            "source": f"body:{heading}",
            "reason": f"`{heading}` records a failed run on HEAD {snapshot.head_sha[:12]}",
        }
    for base_kind in ("base_moved", "base_unbound"):
        if base_kind in values:
            return {
                "id": "verification",
                "state": "stale",
                "severity": "error",
                "trust": "self-reported",
                "observedSha": snapshot.head_sha,
                "stalenessKind": base_kind,
                "source": f"body:{heading}",
                "reason": f"`{heading}` names HEAD {snapshot.head_sha[:12]} ({base_kind})",
            }
    if "dirty" in values:
        return {
            "id": "verification",
            "state": "missing",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": snapshot.head_sha,
            "source": f"body:{heading}",
            "reason": f"`{heading}` names HEAD {snapshot.head_sha[:12]} with uncommitted changes present",
        }
    if "pending" in values:
        return {
            "id": "verification",
            "state": "missing",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": None,
            "source": f"body:{heading}",
            "reason": f"`{heading}` records a run pending on HEAD {snapshot.head_sha[:12]}",
        }
    if "pass" in values:
        return {
            "id": "verification",
            "state": "current",
            "severity": "ok",
            "trust": "self-reported",
            "observedSha": snapshot.head_sha,
            "source": f"body:{heading}",
            "reason": f"`{heading}` names passing HEAD {snapshot.head_sha[:12]} (self-reported)",
        }
    return None


def _match_pr_command_line(line: str, command: str) -> bool:
    cmd_match = _CMD_KEY.search(line)
    if cmd_match is None:
        return False
    return normalize_argv(cmd_match.group(1).strip()) == normalize_argv(command)


def _eval_pr_verification(
    policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot, gate: str = DEFAULT_GATE
) -> dict[str, Any]:
    heading = policy.verification.heading
    sections = pr_body.extract_sections(snapshot.body or "", heading)
    if not sections:
        return {
            "id": "verification",
            "state": "missing",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": None,
            "source": f"body:{heading}",
            "reason": f"PR body has no `{heading}` section",
        }
    lines = [line for section in sections for line in section]
    ver_lines = [line for line in lines if not _is_review_entry(line)]
    if policy.verification.phases:
        return _eval_pr_verification_phases(
            policy.verification.phases, ver_lines, heading, snapshot, gate
        )
    if policy.verification.command is not None:
        ver_lines = [
            line for line in ver_lines if _match_pr_command_line(line, policy.verification.command)
        ]
    head_item = _eval_pr_verification_head(ver_lines, heading, snapshot)
    if head_item is not None:
        return head_item

    passing_lines = [line for line in ver_lines if _line_verdict(line) == "pass"]
    matched_clean = _resolve_unique_shas(
        pr_body.extract_shas(passing_lines, reject_dirty=True), snapshot
    )
    if matched_clean:
        order = {sha: idx for idx, sha in enumerate(snapshot.pr_commits)}
        newest = max(matched_clean, key=lambda s: order.get(s, -1))
        rel = snapshot.commit_relation(newest, snapshot.head_sha)
        return _stale_pr_item(
            "verification",
            heading,
            newest,
            rel,
            warn_on_base_merge=False,
            label=f"`{heading}` names older commit",
        )

    return {
        "id": "verification",
        "state": "missing",
        "severity": "error",
        "trust": "self-reported",
        "observedSha": None,
        "source": f"body:{heading}",
        "reason": f"`{heading}` names no passing commit SHA from this pull request",
    }


def _select_review(reviews: tuple[ReviewReceipt, ...], head_sha: str) -> ReviewReceipt:
    """Newest receipt naming HEAD as reviewed or fixed-through, else the newest receipt.

    A late result for an older commit cannot shadow the review of HEAD, and since
    it does not name HEAD, it is judged by the commits that landed after it.
    """
    on_head = [r for r in reviews if head_sha in (r.reviewed_head, r.fixed_through)]
    return on_head[-1] if on_head else reviews[-1]


def _track_skip(
    policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot
) -> dict[str, Any] | None:
    track = snapshot.track
    if track is None or track in policy.review.tracks:
        return None
    return {
        "id": "review",
        "state": "skipped",
        "severity": "ok",
        "trust": "policy",
        "observedSha": snapshot.head_sha,
        "source": f"track:{track}",
        "reason": f"{track} track not in evidence.review.tracks",
    }


def _eval_local_review(
    policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot
) -> dict[str, Any]:
    skipped = _track_skip(policy, snapshot)
    if skipped is not None:
        return skipped
    if snapshot.receipts.corrupt:
        return {
            "id": "review",
            "state": "unknown",
            "severity": "error",
            "trust": "declarative",
            "observedSha": None,
            "source": "receipt:sdlc/evidence",
            "reason": f"corrupt receipt file(s): {', '.join(snapshot.receipts.corrupt)}",
        }
    if not snapshot.receipts.reviews:
        return {
            "id": "review",
            "state": "missing",
            "severity": "error",
            "trust": "declarative",
            "observedSha": None,
            "source": "receipt:none",
            "reason": "no pre-PR review receipt recorded",
        }
    latest = _select_review(snapshot.receipts.reviews, snapshot.head_sha)
    source = f"receipt:{latest.file}"
    if latest.open_blockers > 0:
        return {
            "id": "review",
            "state": "blocked",
            "severity": "error",
            "persistent": True,
            "trust": "declarative",
            "observedSha": latest.reviewed_head,
            "source": source,
            "reason": f"{latest.open_blockers} open blocker(s) recorded by {latest.reviewer}",
        }
    if snapshot.head_sha in (latest.reviewed_head, latest.fixed_through):
        return _review_on_head_item(latest, snapshot, source)
    return _review_older_item(latest, snapshot, source)


def _review_on_head_item(
    latest: ReviewReceipt, snapshot: EvidenceSnapshot, source: str
) -> dict[str, Any]:
    if not _same_base(latest.base_sha, snapshot.base_sha):
        kind = "base_unbound" if latest.base_sha is None else "base_moved"
        return {
            "id": "review",
            "state": "stale",
            "severity": "error",
            "trust": "declarative",
            "observedSha": latest.reviewed_head,
            "stalenessKind": kind,
            "source": source,
            "reason": f"review on {latest.reviewed_head[:12]} does not match current base ({kind})",
        }
    if latest.reviewed_head == snapshot.head_sha:
        return {
            "id": "review",
            "state": "current",
            "severity": "ok",
            "trust": "declarative",
            "observedSha": latest.reviewed_head,
            "source": source,
            "reason": f"reviewed by {latest.reviewer} on {latest.reviewed_head[:12]}",
        }
    return {
        "id": "review",
        "state": "fixes-after-review",
        "severity": "warning",
        "trust": "declarative",
        "observedSha": latest.reviewed_head,
        "fixedThrough": latest.fixed_through,
        "source": source,
        "reason": (
            f"reviewed on {latest.reviewed_head[:12]}, blocker fixes committed through "
            f"{latest.fixed_through[:12]}"
        ),
    }


def _review_older_item(
    latest: ReviewReceipt, snapshot: EvidenceSnapshot, source: str
) -> dict[str, Any]:
    anchor = latest.fixed_through
    rel = snapshot.commit_relation(anchor, snapshot.head_sha)
    if rel == "unknown":
        return {
            "id": "review",
            "state": "unknown",
            "severity": "error",
            "trust": "declarative",
            "observedSha": anchor,
            "source": source,
            "reason": f"review recorded at {anchor[:12]}; commit ancestry to HEAD is unavailable",
        }
    if rel == "base_merge_only":
        return {
            "id": "review",
            "state": "stale",
            "severity": "warning",
            "trust": "declarative",
            "observedSha": anchor,
            "stalenessKind": "base_merge_only",
            "source": source,
            "reason": f"clean base merge landed after review at {anchor[:12]}",
        }
    return {
        "id": "review",
        "state": "stale",
        "severity": "error",
        "trust": "declarative",
        "observedSha": anchor,
        "stalenessKind": "code_commits",
        "source": source,
        "reason": f"new code commits landed after review at {anchor[:12]}",
    }


def _eval_fixes_after_review_line(
    line: str, heading: str, snapshot: EvidenceSnapshot
) -> dict[str, Any] | None:
    m = _FIXES_AFTER_REVIEW.search(line)
    if not m:
        return None
    reviewed_sha = _match_pr_sha(m.group(1), snapshot.head_sha, snapshot.pr_commits)
    fixed_sha = _match_pr_sha(m.group(2), snapshot.head_sha, snapshot.pr_commits)
    if reviewed_sha is None:
        return None
    if fixed_sha == snapshot.head_sha:
        if _FAIL_RESULT.search(_result_text(line)):
            return {
                "id": "review",
                "state": "blocked",
                "severity": "error",
                "persistent": True,
                "trust": "self-reported",
                "observedSha": snapshot.head_sha,
                "source": f"body:{heading}",
                "reason": f"`{heading}` records a failed review on HEAD {snapshot.head_sha[:12]}",
            }
        base_state = _line_base_state(line, snapshot.base_sha)
        if base_state != "pass":
            return {
                "id": "review",
                "state": "stale",
                "severity": "error",
                "trust": "self-reported",
                "observedSha": reviewed_sha,
                "stalenessKind": base_state,
                "source": f"body:{heading}",
                "reason": f"review on {reviewed_sha[:12]} does not match current base ({base_state})",
            }
        return {
            "id": "review",
            "state": "fixes-after-review",
            "severity": "warning",
            "trust": "self-reported",
            "observedSha": reviewed_sha,
            "fixedThrough": fixed_sha,
            "source": f"body:{heading}",
            "reason": f"reviewed on {reviewed_sha[:12]}, blocker fixes committed through {fixed_sha[:12]}",
        }
    return None


def _eval_older_fixes_after_review(
    review_lines: list[str], heading: str, snapshot: EvidenceSnapshot
) -> dict[str, Any] | None:
    for line in reversed(review_lines):
        m = _FIXES_AFTER_REVIEW.search(line)
        if not m:
            continue
        reviewed_sha = _match_pr_sha(m.group(1), snapshot.head_sha, snapshot.pr_commits)
        fixed_sha = _match_pr_sha(m.group(2), snapshot.head_sha, snapshot.pr_commits)
        if reviewed_sha is None or fixed_sha is None or fixed_sha == snapshot.head_sha:
            continue
        rel = snapshot.commit_relation(fixed_sha, snapshot.head_sha)
        return _stale_pr_item(
            "review",
            heading,
            fixed_sha,
            rel,
            warn_on_base_merge=True,
            label="review fixed through older commit",
        )
    return None


def _review_line_verdict(line: str, base_sha: str | None) -> str | None:
    result = _result_text(line)
    if _PENDING_RESULT.search(result):
        return "pending"
    if _FAIL_RESULT.search(result):
        return "fail"
    if _CLEAN_REVIEW_LINE.search(result):
        return _line_base_state(line, base_sha)
    return None


def _latest_pr_review_head(plain_lines: list[str], snapshot: EvidenceSnapshot) -> str | None:
    latest: str | None = None
    for line in plain_lines:
        shas = _resolve_unique_shas(pr_body.extract_shas([line], reject_dirty=True), snapshot)
        if snapshot.head_sha not in shas:
            continue
        verdict = _review_line_verdict(line, snapshot.base_sha)
        if verdict is not None:
            latest = verdict
    return latest


def _plain_review_head_item(
    verdict: str, heading: str, snapshot: EvidenceSnapshot
) -> dict[str, Any]:
    if verdict == "fail":
        return {
            "id": "review",
            "state": "blocked",
            "severity": "error",
            "persistent": True,
            "trust": "self-reported",
            "observedSha": snapshot.head_sha,
            "source": f"body:{heading}",
            "reason": f"`{heading}` records a failed review on HEAD {snapshot.head_sha[:12]}",
        }
    if verdict == "pending":
        return {
            "id": "review",
            "state": "missing",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": None,
            "source": f"body:{heading}",
            "reason": f"`{heading}` records review pending on HEAD {snapshot.head_sha[:12]}",
        }
    if verdict == "pass":
        return {
            "id": "review",
            "state": "current",
            "severity": "ok",
            "trust": "self-reported",
            "observedSha": snapshot.head_sha,
            "source": f"body:{heading}",
            "reason": f"`{heading}` names clean review on HEAD {snapshot.head_sha[:12]} (self-reported)",
        }
    return {
        "id": "review",
        "state": "stale",
        "severity": "error",
        "trust": "self-reported",
        "observedSha": snapshot.head_sha,
        "stalenessKind": verdict,
        "source": f"body:{heading}",
        "reason": f"`{heading}` review on HEAD {snapshot.head_sha[:12]} ({verdict})",
    }


def _eval_pr_review_head(
    review_lines: list[str], heading: str, snapshot: EvidenceSnapshot
) -> dict[str, Any] | None:
    plain_lines = [line for line in review_lines if not _FIXES_AFTER_REVIEW.search(line)]
    # A failed plain review on HEAD never gets hidden by an older or non-HEAD fixes-after-review line.
    if _latest_pr_review_head(plain_lines, snapshot) == "fail":
        return _plain_review_head_item("fail", heading, snapshot)
    for line in reversed(review_lines):
        if _FIXES_AFTER_REVIEW.search(line):
            item = _eval_fixes_after_review_line(line, heading, snapshot)
            if item is not None:
                return item
            continue
        shas = _resolve_unique_shas(pr_body.extract_shas([line], reject_dirty=True), snapshot)
        if snapshot.head_sha not in shas:
            continue
        verdict = _review_line_verdict(line, snapshot.base_sha)
        if verdict is not None:
            return _plain_review_head_item(verdict, heading, snapshot)
    return None


def _eval_pr_review_lines(
    review_lines: list[str], heading: str, snapshot: EvidenceSnapshot
) -> dict[str, Any]:
    if any(_BLOCKED_REVIEW_LINE.search(_result_text(line)) for line in review_lines):
        return {
            "id": "review",
            "state": "blocked",
            "severity": "error",
            "persistent": True,
            "trust": "self-reported",
            "observedSha": snapshot.head_sha,
            "source": f"body:{heading}",
            "reason": f"`{heading}` records an open review blocker",
        }
    head_item = _eval_pr_review_head(review_lines, heading, snapshot)
    if head_item is not None:
        return head_item
    older_fixes = _eval_older_fixes_after_review(review_lines, heading, snapshot)
    if older_fixes is not None:
        return older_fixes
    plain_lines = [line for line in review_lines if not _FIXES_AFTER_REVIEW.search(line)]
    clean_older = [
        line
        for line in plain_lines
        if _CLEAN_REVIEW_LINE.search(_result_text(line))
        and not _FAIL_RESULT.search(_result_text(line))
    ]
    matched = _resolve_unique_shas(pr_body.extract_shas(clean_older, reject_dirty=True), snapshot)
    if matched:
        order = {sha: idx for idx, sha in enumerate(snapshot.pr_commits)}
        newest = max(matched, key=lambda s: order.get(s, -1))
        rel = snapshot.commit_relation(newest, snapshot.head_sha)
        return _stale_pr_item(
            "review",
            heading,
            newest,
            rel,
            warn_on_base_merge=True,
            label="review names older commit",
        )
    return {
        "id": "review",
        "state": "missing",
        "severity": "error",
        "trust": "self-reported",
        "observedSha": None,
        "source": f"body:{heading}",
        "reason": f"`{heading}` review line names no passing commit SHA from this pull request",
    }


def _eval_pr_body_review(
    policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot
) -> dict[str, Any]:
    heading = policy.review.heading
    sections = pr_body.extract_sections(snapshot.body or "", heading)
    if not sections:
        return {
            "id": "review",
            "state": "missing",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": None,
            "source": f"body:{heading}",
            "reason": f"PR body has no `{heading}` section",
        }
    lines = [line for section in sections for line in section]
    review_lines = [line for line in lines if _is_review_entry(line)]
    if not review_lines:
        return {
            "id": "review",
            "state": "missing",
            "severity": "error",
            "trust": "self-reported",
            "observedSha": None,
            "source": f"body:{heading}",
            "reason": f"`{heading}` has no review entry with a commit SHA",
        }
    return _eval_pr_review_lines(review_lines, heading, snapshot)


def _eval_pr_review(policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot) -> dict[str, Any]:
    rev = policy.review
    # Sticky block label check runs FIRST and fails closed if labels could not be read,
    # even when the PR author is in skip_authors.
    if rev.block_label is not None:
        if snapshot.labels is None:
            return {
                "id": "review",
                "state": "unknown",
                "severity": "error",
                "trust": "remote-label",
                "observedSha": snapshot.head_sha,
                "source": f"label:{rev.block_label}",
                "reason": "PR labels could not be read",
            }
        if any(lbl.lower() == rev.block_label.lower() for lbl in snapshot.labels):
            return {
                "id": "review",
                "state": "blocked",
                "severity": "error",
                "persistent": True,
                "trust": "remote-label",
                "observedSha": snapshot.head_sha,
                "source": f"label:{rev.block_label}",
                "reason": f"blocking label `{rev.block_label}` persists across pushes until cleared",
            }

    skipped = _track_skip(policy, snapshot)
    if skipped is not None:
        return skipped
    if snapshot.author and any(
        snapshot.author.lower() == login.lower() for login in rev.skip_authors
    ):
        return {
            "id": "review",
            "state": "skipped",
            "severity": "ok",
            "trust": "policy",
            "observedSha": snapshot.head_sha,
            "source": "policy:skip_authors",
            "reason": f"author `{snapshot.author}` is in review.skip_authors",
        }

    return _eval_pr_body_review(policy, snapshot)


def _eval_local_items(
    policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot, gate: str
) -> list[dict[str, Any]]:
    ver_item = _eval_local_verification(policy, snapshot, gate)
    rev_item = _eval_local_review(policy, snapshot)
    if snapshot.body is not None and policy.declared:
        if ver_item["severity"] != "error":
            body_ver = _eval_pr_verification(policy, snapshot, gate)
            if body_ver["severity"] == "error":
                ver_item = body_ver
        if rev_item["severity"] != "error" and rev_item["state"] != "skipped":
            body_rev = _eval_pr_body_review(policy, snapshot)
            if body_rev["severity"] == "error":
                rev_item = body_rev
    return [ver_item, rev_item]


def evaluate(
    policy: overlay.EvidenceConfig, snapshot: EvidenceSnapshot, gate: str = DEFAULT_GATE
) -> tuple[dict[str, Any], int]:
    """Pure evaluation of `verification` and `review` evidence at `gate`. Zero I/O.

    The merge gate requires every step; the publish gate only the steps whose
    `blocks` is `publish`. Steps the gate does not require carry `gate: merge`.
    """
    if gate not in GATES:
        raise ValueError(f"unknown evidence gate `{gate}`")
    if snapshot.mode == "local":
        items = _eval_local_items(policy, snapshot, gate)
    else:
        items = [
            _eval_pr_verification(policy, snapshot, gate),
            _eval_pr_review(policy, snapshot),
        ]
    if not _required_at(policy.review.blocks, gate):
        items[1] = _defer_item(items[1])

    errors = [i for i in items if i["severity"] == "error"]
    if not policy.declared and snapshot.mode == "local":
        status = "unconfigured"
        code = 0
    elif errors:
        status = "unknown" if all(i["state"] == "unknown" for i in errors) else "fail"
        code = EXIT_UNMET
    else:
        status = "pass"
        code = 0

    target: dict[str, Any] = {
        "headSha": snapshot.head_sha,
        "treeSha": snapshot.tree_sha,
        "baseRef": snapshot.base_ref,
        "baseSha": snapshot.base_sha,
        "policyCommit": snapshot.policy_commit,
    }
    if snapshot.mode == "pr":
        target["repo"] = snapshot.repo_slug
        target["pr"] = snapshot.pr_number
        target["url"] = snapshot.pr_url

    payload: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "mode": snapshot.mode,
        "gate": gate,
        "configured": policy.declared,
        "status": status,
        "target": target,
        "items": items,
    }
    return payload, code


def _load_policy(
    repo: Path, *, require_configured: bool
) -> tuple[overlay.EvidenceConfig, str | None]:
    loaded = overlay.load(repo)
    if loaded.evidence_problems:
        first = loaded.evidence_problems[0]
        where = f"{first.path}:{first.line}" if first.line else first.path
        raise UsageError(
            f"invalid `evidence` overlay config ({where}): {first.message}",
            "fix the `evidence` section in .ai/sdlc/overlay.yaml and run `sdlc-tools inspect`",
        )
    if require_configured and not loaded.evidence.declared:
        raise UsageError(
            "this repository has no `evidence` section in .ai/sdlc/overlay.yaml",
            "add an opt-in `evidence:` block to .ai/sdlc/overlay.yaml on the base branch before running PR mode",
        )
    policy_commit_proc = _git(repo, "rev-parse", "HEAD")
    policy_commit = (
        policy_commit_proc.stdout.strip().lower() if policy_commit_proc.returncode == 0 else None
    )
    return loaded.evidence, policy_commit


def collect_local(
    repo: Path,
    *,
    base_ref: str,
    body_file: Path | None = None,
    track: str | None = None,
) -> tuple[overlay.EvidenceConfig, EvidenceSnapshot]:
    head_sha = _git_ok(repo, "rev-parse", "HEAD").lower()
    tree_sha = _git_ok(repo, "rev-parse", "HEAD^{tree}").lower()
    base_sha = resolve_commit(repo, base_ref)
    policy, policy_commit = _load_local_policy(repo, base_sha)
    clean = working_tree_clean(repo)
    base_merged = _git(repo, "merge-base", "--is-ancestor", base_sha, head_sha).returncode == 0
    body_text: str | None = None
    if body_file is not None:
        try:
            body_text = body_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise UsageError(
                f"cannot read --body-file `{body_file}`: {exc}",
                "pass a readable UTF-8 markdown file path",
            ) from None
    commits_proc = _git(repo, "rev-list", "--reverse", f"{base_sha}..{head_sha}")
    pr_commits = (
        tuple(line.strip().lower() for line in commits_proc.stdout.splitlines() if line.strip())
        if commits_proc.returncode == 0
        else (head_sha,)
    )
    receipts = load_receipts(repo)
    snapshot = EvidenceSnapshot(
        mode="local",
        head_sha=head_sha,
        tree_sha=tree_sha,
        base_ref=base_ref,
        base_sha=base_sha,
        policy_commit=policy_commit,
        track=track,
        working_tree_clean=clean,
        base_merged=base_merged,
        body=body_text,
        pr_commits=pr_commits,
        receipts=receipts,
        commit_relation=lambda a, b: classify_commits_since(repo, a, b, base_sha),
    )
    return policy, snapshot


def _consume_commits_page(
    pull: pr.PullRef, node: dict[str, Any], commits: list[str]
) -> tuple[str | None, bool]:
    commit_conn = node.get("commits")
    if not (isinstance(commit_conn, dict) and isinstance(commit_conn.get("nodes"), list)):
        raise ToolError(f"pull request {pull.ref} returned unreadable commits")
    for entry in commit_conn["nodes"]:
        oid = ((entry or {}).get("commit") or {}).get("oid")
        if isinstance(oid, str) and oid:
            commits.append(oid.lower())
    page_info = commit_conn.get("pageInfo")
    if not (isinstance(page_info, dict) and isinstance(page_info.get("hasNextPage"), bool)):
        raise ToolError(f"pull request {pull.ref} returned incomplete commit pagination")
    if not page_info["hasNextPage"]:
        return None, True
    end_cursor = page_info.get("endCursor")
    if not (isinstance(end_cursor, str) and end_cursor):
        raise ToolError(f"pull request {pull.ref} commit pagination missing endCursor")
    return end_cursor, False


def _consume_labels_page(
    node: dict[str, Any], labels: list[str]
) -> tuple[list[str] | None, str | None, bool]:
    labels_conn = node.get("labels")
    if not (isinstance(labels_conn, dict) and isinstance(labels_conn.get("nodes"), list)):
        return None, None, True
    page_info = labels_conn.get("pageInfo")
    if not (isinstance(page_info, dict) and isinstance(page_info.get("hasNextPage"), bool)):
        return None, None, True
    for item in labels_conn["nodes"]:
        if not (isinstance(item, dict) and isinstance(item.get("name"), str)):
            return None, None, True
        labels.append(str(item["name"]))
    if not page_info["hasNextPage"]:
        return labels, None, True
    end_cursor = page_info.get("endCursor")
    if not (isinstance(end_cursor, str) and end_cursor):
        return None, None, True
    return labels, end_cursor, False


def _fetch_pr_node(
    pull: pr.PullRef,
) -> tuple[dict[str, Any], tuple[str, ...], list[str] | None]:
    commits: list[str] = []
    commits_cursor: str | None = None
    commits_done = False
    labels: list[str] | None = []
    labels_cursor: str | None = None
    labels_done = False
    pr_node: dict[str, Any] | None = None
    while not (commits_done and labels_done):
        data = graphql(
            _PR_EVIDENCE_QUERY,
            owner=pull.owner,
            repo=pull.repo,
            number=pull.number,
            commitsCursor=commits_cursor,
            labelsCursor=labels_cursor,
        )
        node = (data.get("repository") or {}).get("pullRequest")
        if not isinstance(node, dict):
            raise ToolError(f"pull request {pull.ref} not found")
        if pr_node is None:
            pr_node = node
        if not commits_done:
            commits_cursor, commits_done = _consume_commits_page(pull, node, commits)
        if not labels_done and labels is not None:
            labels, labels_cursor, labels_done = _consume_labels_page(node, labels)
    assert pr_node is not None
    return pr_node, tuple(commits), labels


def _resolve_trusted_base_commit(repo: Path, base_sha: str | None, base_ref: str) -> str:
    """Resolve the trusted base commit for PR-mode policy loading (never the PR head)."""
    if base_sha:
        if _commit_exists(repo, base_sha):
            return base_sha.lower()
        raise ToolError(
            f"cannot load trusted base policy: base commit `{base_sha}` is not available locally; "
            f"fetch `origin/{base_ref}` first"
        )
    for ref in (f"origin/{base_ref}", base_ref):
        proc = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip().lower()
    raise ToolError(
        f"cannot load trusted base policy: neither `{base_ref}` nor `origin/{base_ref}` is available locally"
    )


def _load_commit_policy(
    repo: Path, policy_commit: str, *, require_configured: bool
) -> overlay.EvidenceConfig:
    tree_entry = _git(repo, "ls-tree", policy_commit, "--", overlay.OVERLAY_PATH)
    if tree_entry.returncode != 0 or not tree_entry.stdout.strip():
        if require_configured:
            raise UsageError(
                f"base commit {policy_commit[:12]} has no `evidence` section in .ai/sdlc/overlay.yaml",
                "add an opt-in `evidence:` block to .ai/sdlc/overlay.yaml on the base branch before running PR mode",
            )
        return overlay.EvidenceConfig()
    mode = tree_entry.stdout.split()[0]
    if mode not in ("100644", "100755"):
        raise UsageError(
            f"invalid `evidence` overlay config ({overlay.OVERLAY_PATH}): base entry is not a regular file",
            "replace .ai/sdlc/overlay.yaml on the base branch with a regular file",
        )
    blob = _git(repo, "show", f"{policy_commit}:{overlay.OVERLAY_PATH}")
    if blob.returncode != 0:
        raise ToolError(f"cannot read `{overlay.OVERLAY_PATH}` from {policy_commit[:12]}")
    config, problems = overlay.parse_evidence(blob.stdout)
    if problems:
        first = problems[0]
        where = f"{first.path}:{first.line}" if first.line else first.path
        raise UsageError(
            f"invalid `evidence` overlay config ({where}): {first.message}",
            "fix the `evidence` section in .ai/sdlc/overlay.yaml on the base branch",
        )
    if require_configured and not config.declared:
        raise UsageError(
            f"base commit {policy_commit[:12]} has no `evidence` section in .ai/sdlc/overlay.yaml",
            "add an opt-in `evidence:` block to .ai/sdlc/overlay.yaml on the base branch before running PR mode",
        )
    return config


def _load_local_policy(repo: Path, base_sha: str) -> tuple[overlay.EvidenceConfig, str | None]:
    """Load local policy from base_sha when base declares `evidence:`, else working tree."""
    base_policy = _load_commit_policy(repo, base_sha, require_configured=False)
    if base_policy.declared:
        return base_policy, base_sha
    worktree_policy, head_commit = _load_policy(repo, require_configured=False)
    if worktree_policy.declared:
        return worktree_policy, head_commit
    return base_policy, base_sha


def _load_pr_policy(
    repo: Path, base_sha: str | None, base_ref: str
) -> tuple[overlay.EvidenceConfig, str]:
    policy_commit = _resolve_trusted_base_commit(repo, base_sha, base_ref)
    config = _load_commit_policy(repo, policy_commit, require_configured=True)
    return config, policy_commit


def collect_github(
    ref: str, repo: Path, track: str | None = None
) -> tuple[overlay.EvidenceConfig, EvidenceSnapshot, Fence]:
    pull = pr.parse_ref(ref, repo)
    pr_node, commits, raw_labels = _fetch_pr_node(pull)

    head_sha = str(pr_node.get("headRefOid") or "").lower()
    if not head_sha:
        raise ToolError(f"pull request {pull.ref} returned no headRefOid")
    base_ref = str(pr_node.get("baseRefName") or "main")
    base_sha_raw = pr_node.get("baseRefOid")
    base_sha = str(base_sha_raw).lower() if isinstance(base_sha_raw, str) and base_sha_raw else None
    policy, policy_commit = _load_pr_policy(repo, base_sha, base_ref)
    raw_author = (pr_node.get("author") or {}).get("login")
    raw_body = str(pr_node.get("body") or "")

    fence = Fence([raw_author, raw_body, *(raw_labels or [])])
    clean_author = fence.clean(raw_author) if isinstance(raw_author, str) else None
    clean_body = fence.clean(raw_body)
    clean_labels = tuple(fence.clean(lbl) for lbl in raw_labels) if raw_labels is not None else None

    snapshot = EvidenceSnapshot(
        mode="pr",
        head_sha=head_sha,
        tree_sha=None,
        base_ref=base_ref,
        base_sha=base_sha,
        policy_commit=policy_commit,
        repo_slug=pull.slug,
        pr_number=pull.number,
        pr_url=str(pr_node.get("url") or f"https://github.com/{pull.slug}/pull/{pull.number}"),
        author=clean_author,
        body=clean_body,
        labels=clean_labels,
        pr_commits=commits,
        commit_relation=lambda a, b: classify_commits_since(repo, a, b, base_sha),
        track=track,
    )
    return policy, snapshot, fence


# --- CLI entry points, help, and schemas ---------------------------------

PR_EVIDENCE_HELP = """\
Usage:
  sdlc-tools pr evidence --base <ref> [--body-file <path>] [--track <track>]
    [--gate publish|merge] [--repo <path>]
  sdlc-tools pr evidence <pr-ref> [--track <track>] [--gate publish|merge]
    [--repo <path>]

  Check whether verification and review evidence match the current commit.
  Passing `--base` runs in local mode against append-only receipts stored
  under `git rev-parse --git-path sdlc/evidence`. Passing a PR number or URL
  runs in PR mode using the target base commit's `.ai/sdlc/overlay.yaml`.

  `--gate` (default `publish`) names the gate being checked. `merge` requires
  every verification phase and the review on the current commit. `publish`
  requires only the steps whose `blocks` is `publish`, the default, so a
  repo without `blocks: merge` steps gets the same result at both gates.
  At the publish gate a `blocks: merge` step never fails the check and
  carries `gate: merge`: a current result keeps its state, a blocked one
  keeps `blocked` with severity `warning`, and anything else is reported as
  `pending` with severity `ok`. Review is skipped when `--track` is not in
  `evidence.review.tracks`, in either mode; without `--track` it is
  required. A PR body line `<step> → pending on <sha>`
  counts as pending, never as a pass.

Output:
  JSON object with `schemaVersion`, `mode`, `gate`, `configured`, `status`,
  `target` and `items` (`verification` and `review`), plus sanitization
  fields in PR mode. Verification phases list their `blocks` and `after`.

Exit codes:
  0  Every required item passed, or local mode with no `evidence:` block.
  1  Git, GitHub CLI or filesystem error.
  2  Wrong arguments, unconfigured PR mode or invalid `evidence:` config.
  3  An item is stale, missing, blocked or unknown (JSON on stdout).

Example:
  uv run --project "$T" sdlc-tools pr evidence --base main
"""

RECORD_VERIFICATION_HELP = """\
Usage:
  sdlc-tools evidence record verification [--phase <name>] [--base <ref>]
    [--repo <path>] -- <command...>

  Run a verification command, check that the working tree is clean before
  and after and that HEAD did not move, and append an immutable receipt
  under `git rev-parse --git-path sdlc/evidence`.

Output:
  JSON object with `receipt`, `path` and `summaryLine` for Verification.

Exit codes:
  0  Command exited 0 on a clean, unchanged tree and receipt was written.
  1  Git, filesystem or command-launch error.
  2  Wrong arguments or command does not match `evidence.verification`.
  3  Command exited non-zero, tree was dirty or HEAD moved (receipt kept).

Example:
  uv run --project "$T" sdlc-tools evidence record verification -- true
"""

RECORD_REVIEW_HELP = """\
Usage:
  sdlc-tools evidence record review --reviewer <name>
    [--reviewed-head <sha>] [--fixed-through <sha>] [--open-blockers <n>]
    [--track <micro|direct|design>] [--base <ref>] [--repo <path>]

  Append an immutable pre-PR review receipt recording the reviewed commit
  and post-fix commit separately under `git rev-parse --git-path
  sdlc/evidence`.

Output:
  JSON object with `receipt`, `path` and `summaryLine` for Verification.

Exit codes:
  0  Review receipt written with zero open blockers.
  1  Git or filesystem error.
  2  Wrong arguments or invalid commit reference.
  3  Review receipt written with one or more open blockers.

Example:
  uv run --project "$T" sdlc-tools evidence record review --reviewer codex
"""

_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "enum": ["verification", "review"]},
        "state": {
            "type": "string",
            "enum": [
                "current",
                "stale",
                "missing",
                "blocked",
                "unknown",
                "skipped",
                "fixes-after-review",
                "pending",
            ],
        },
        "gate": {"type": "string", "enum": ["merge"]},
        "severity": {"type": "string", "enum": ["ok", "warning", "error"]},
        "trust": {
            "type": "string",
            "enum": ["local-receipt", "declarative", "self-reported", "remote-label", "policy"],
        },
        "observedSha": {"type": ["string", "null"]},
        "fixedThrough": {"type": "string"},
        "persistent": {"type": "boolean"},
        "stalenessKind": {
            "type": "string",
            "enum": [
                "code_commits",
                "base_merge_only",
                "dirty_tree",
                "base_moved",
                "base_unbound",
                "unknown",
            ],
        },
        "source": {"type": "string"},
        "reason": {"type": "string"},
        "phases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "state": {"type": "string"},
                    "observedSha": {"type": ["string", "null"]},
                    "blocks": {"type": "string", "enum": list(GATES)},
                    "after": {"type": ["string", "null"]},
                    "gate": {"type": "string", "enum": ["merge"]},
                },
                "required": ["name", "state", "observedSha", "blocks", "after"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["id", "state", "severity", "trust", "observedSha", "source", "reason"],
    "additionalProperties": False,
}

PR_EVIDENCE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "schemaVersion": {"type": "integer", "const": SCHEMA_VERSION},
        "mode": {"type": "string", "enum": ["local", "pr"]},
        "gate": {"type": "string", "enum": list(GATES)},
        "configured": {"type": "boolean"},
        "status": {"type": "string", "enum": ["pass", "fail", "unknown", "unconfigured"]},
        "target": {
            "type": "object",
            "properties": {
                "headSha": {"type": "string"},
                "treeSha": {"type": ["string", "null"]},
                "baseRef": {"type": "string"},
                "baseSha": {"type": ["string", "null"]},
                "policyCommit": {"type": ["string", "null"]},
                "repo": {"type": ["string", "null"]},
                "pr": {"type": ["integer", "null"]},
                "url": {"type": ["string", "null"]},
            },
            "required": ["headSha", "treeSha", "baseRef", "baseSha", "policyCommit"],
            "additionalProperties": False,
        },
        "items": {"type": "array", "items": _ITEM_SCHEMA},
        **REPORT_SCHEMA,
    },
    "required": ["schemaVersion", "mode", "gate", "configured", "status", "target", "items"],
    "additionalProperties": False,
}

RECORD_VERIFICATION_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "receipt": {"type": "object"},
        "path": {"type": "string"},
        "summaryLine": {"type": "string"},
    },
    "required": ["receipt", "path", "summaryLine"],
    "additionalProperties": False,
}

RECORD_REVIEW_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "receipt": {"type": "object"},
        "path": {"type": "string"},
        "summaryLine": {"type": "string"},
    },
    "required": ["receipt", "path", "summaryLine"],
    "additionalProperties": False,
}


def run_pr_evidence(args: list[str]) -> int:
    parsed = parse(
        "pr evidence",
        args,
        optional=("pr",),
        options=("--base", "--body-file", "--track", "--gate", "--repo"),
    )
    repo = (
        repo_root(Path(parsed.options["--repo"]))
        if "--repo" in parsed.options
        else repo_root(Path.cwd())
    )
    base_ref = parsed.options.get("--base")
    body_opt = parsed.options.get("--body-file")
    track = parsed.options.get("--track")
    if track is not None and track not in TRACKS:
        raise UsageError(
            f"pr evidence: --track must be one of {', '.join(TRACKS)}, got `{track}`",
            f"pass --track with one of: {', '.join(TRACKS)}",
        )
    gate = parsed.options.get("--gate", DEFAULT_GATE)
    if gate not in GATES:
        raise UsageError(
            f"pr evidence: --gate must be one of {', '.join(GATES)}, got `{gate}`",
            f"pass --gate with one of: {', '.join(GATES)}",
        )
    if base_ref is not None and parsed.positionals:
        raise UsageError(
            "pr evidence: pass either `--base <ref>` for local mode or `<pr-ref>` for PR mode, not both",
            "run `sdlc-tools pr evidence --help` for both forms",
        )
    if base_ref is None and not parsed.positionals:
        raise UsageError(
            "pr evidence needs `--base <ref>` or `<pr-ref>`",
            "pass `--base origin/main` for local mode, or a PR number for PR mode",
        )
    if base_ref is not None:
        body_file = Path(body_opt) if body_opt is not None else None
        policy, snapshot = collect_local(repo, base_ref=base_ref, body_file=body_file, track=track)
        payload, code = evaluate(policy, snapshot, gate)
    else:
        if body_opt is not None:
            raise UsageError(
                "pr evidence: --body-file applies only with --base",
                "omit --body-file in PR mode",
            )
        policy, snapshot, fence = collect_github(parsed.positionals[0], repo, track=track)
        payload, code = evaluate(policy, snapshot, gate)
        payload.update(fence.report())
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return code


def run_record_verification(args: list[str]) -> int:
    parsed = parse(
        "evidence record verification",
        args,
        required=("command",),
        options=("--phase", "--base", "--repo"),
        variadic=True,
    )
    repo = (
        repo_root(Path(parsed.options["--repo"]))
        if "--repo" in parsed.options
        else repo_root(Path.cwd())
    )
    base_ref = parsed.options.get("--base")
    if base_ref is not None:
        policy, _ = _load_local_policy(repo, resolve_commit(repo, base_ref))
    else:
        policy, _ = _load_policy(repo, require_configured=False)
    receipt, written, summary = record_verification(
        repo,
        policy,
        argv=parsed.positionals,
        phase=parsed.options.get("--phase"),
        base_ref=base_ref,
    )
    print(
        json.dumps(
            {"receipt": receipt.as_json(), "path": str(written), "summaryLine": summary},
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0 if receipt.passed else EXIT_UNMET


def run_record_review(args: list[str]) -> int:
    parsed = parse(
        "evidence record review",
        args,
        options=(
            "--reviewer",
            "--reviewed-head",
            "--fixed-through",
            "--open-blockers",
            "--track",
            "--base",
            "--repo",
        ),
    )
    reviewer = parsed.options.get("--reviewer")
    if not reviewer:
        raise UsageError(
            "evidence record review requires --reviewer <name>",
            "pass --reviewer <name>, such as --reviewer review-change",
        )
    raw_blockers = parsed.options.get("--open-blockers", "0")
    try:
        open_blockers = int(raw_blockers)
    except ValueError:
        raise UsageError(
            f"evidence record review: --open-blockers must be an integer, got `{raw_blockers}`",
            "pass 0 or a positive integer",
        ) from None
    repo = (
        repo_root(Path(parsed.options["--repo"]))
        if "--repo" in parsed.options
        else repo_root(Path.cwd())
    )
    receipt, written, summary = record_review(
        repo,
        reviewer=reviewer,
        reviewed_head=parsed.options.get("--reviewed-head"),
        fixed_through=parsed.options.get("--fixed-through"),
        open_blockers=open_blockers,
        track=parsed.options.get("--track"),
        base_ref=parsed.options.get("--base"),
    )
    print(
        json.dumps(
            {"receipt": receipt.as_json(), "path": str(written), "summaryLine": summary},
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0 if receipt.open_blockers == 0 else EXIT_UNMET
