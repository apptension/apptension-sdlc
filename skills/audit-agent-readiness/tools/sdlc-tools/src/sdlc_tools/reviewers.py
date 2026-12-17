"""Resolve the repo's configured automated reviewers from overlay and bindings.

Shared by `sdlc-tools pr status`, `sdlc-tools inspect`, and downstream
commands that need the repo's named reviewers (such as auto-merge checks).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from . import overlay
from .bindings import Bindings, read_bindings, repo_root
from .overlay import Reviewer

AUTOMATED_REVIEWER_ROW = "Automated reviewer"
BUNDLED_REVIEW_CHECK = "Automated Code Review"
BUNDLED_LOGINS = frozenset({"github-actions[bot]", "github-actions"})

_BUNDLED_ROW = re.compile(r"^(?:automated_reviewer\s*=\s*)?(claude|codex)$", re.IGNORECASE)
_NO_REVIEWER_ROW = re.compile(
    r"^(?:"
    r"unknown|"
    r"n/a|"
    r"off|"
    r"disabled|"
    r"not\s+(?:adopted|configured|set|installed|enabled|used)|"
    r"none(?:\b.*)?|"
    r"no(?:\s+(?:automated\s+|ci\s+)?reviewer\b.*|\s+ci\b.*|$)"
    r")$",
    re.IGNORECASE,
)


def _strip_cell(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == "`" and text[-1] == "`":
        text = text[1:-1].strip()
    return text


def classify_binding(value: str | None) -> Literal["bundled", "none", "unrecognised"]:
    """Classify an `Automated reviewer` binding cell."""
    if value is None or not value.strip():
        return "none"
    cleaned = _strip_cell(value)
    if not cleaned:
        return "unrecognised"
    if _NO_REVIEWER_ROW.fullmatch(cleaned):
        return "none"
    if _BUNDLED_ROW.fullmatch(cleaned):
        return "bundled"
    return "unrecognised"


@dataclass(frozen=True)
class ReviewConfig:
    """Resolved reviewer configuration for a repository."""

    source: Literal["overlay", "bundled", "none"]
    reviewers: tuple[Reviewer, ...]

    @property
    def uses_bundled(self) -> bool:
        return self.source == "bundled"

    @property
    def has_reviewers(self) -> bool:
        return bool(self.reviewers)

    def logins(self) -> frozenset[str]:
        if self.uses_bundled:
            return BUNDLED_LOGINS
        return frozenset(entry.login for entry in self.reviewers)

    def matches_login(self, login: str) -> bool:
        lowered = login.lower()
        return any(candidate.lower() == lowered for candidate in self.logins())

    def named_checks(self) -> tuple[str, ...]:
        """Distinct check names configured on reviewers, in declaration order."""
        return tuple(
            dict.fromkeys(entry.check for entry in self.reviewers if entry.check is not None)
        )

    def expected_checks(self, reviewed_logins: Iterable[str] = ()) -> tuple[str, ...]:
        """Review checks expected on a head commit.

        For the bundled workflow, `Automated Code Review` is always expected.
        For overlay-named reviewers, each reviewer's `check` is expected until
        that reviewer has submitted a review on the head commit.
        """
        if self.uses_bundled:
            return (BUNDLED_REVIEW_CHECK,)
        reviewed = {login.lower() for login in reviewed_logins}
        checks = [
            entry.check
            for entry in self.reviewers
            if entry.check is not None and entry.login.lower() not in reviewed
        ]
        return tuple(dict.fromkeys(checks))


def resolve_reviewers(bindings: Bindings, loaded: overlay.Loaded) -> ReviewConfig:
    """Resolve configured reviewers from an overlay and Dev flow bindings.

    When `.ai/sdlc/overlay.yaml` declares `review.reviewers`, it overrides the
    `Automated reviewer` binding row. Otherwise, only bundled-workflow values
    (`claude`, `codex`, `AUTOMATED_REVIEWER=claude`, `AUTOMATED_REVIEWER=codex`)
    resolve to the bundled workflow.
    """
    if loaded.review.declared:
        return ReviewConfig(source="overlay", reviewers=loaded.review.reviewers)
    if classify_binding(bindings.value(AUTOMATED_REVIEWER_ROW)) == "bundled":
        return ReviewConfig(
            source="bundled",
            reviewers=(Reviewer(login="github-actions[bot]", check=BUNDLED_REVIEW_CHECK),),
        )
    return ReviewConfig(source="none", reviewers=())


def load_reviewers(repo: Path) -> ReviewConfig:
    """Load bindings and overlay from `repo` and resolve its configured reviewers."""
    root = repo_root(repo)
    return resolve_reviewers(read_bindings(root), overlay.load(root))
