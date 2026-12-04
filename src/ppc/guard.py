"""Test-split guard (CLAUDE.md research rule 1), enforced in code rather than by convention.

Every loader that hands labels or features to a model calls `assert_split_allowed(split)`.
The test split is refused unless the Git tag `policy-v1.0` exists, i.e. until the label
scheme, splits, models and policy thresholds are frozen. Validation and train are always
allowed. The check reads the repository's tags; a test may monkeypatch `tag_exists`.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REQUIRED_TAG = "policy-v1.0"
OPEN_SPLITS = frozenset({"train", "val"})


class TestSplitLocked(PermissionError):
    """Raised when code tries to read the test split before the policy freeze."""


def tag_exists(tag: str, repo: Path = REPO) -> bool:
    r = subprocess.run(
        ["git", "-C", str(repo), "tag", "--list", tag], capture_output=True, text=True
    )
    return r.returncode == 0 and r.stdout.strip() == tag


def assert_split_allowed(split: str) -> None:
    if split in OPEN_SPLITS:
        return
    if split != "test":
        raise ValueError(f"unknown split {split!r}; expected train, val or test")
    if not tag_exists(REQUIRED_TAG):
        raise TestSplitLocked(
            f"the test split is locked until tag {REQUIRED_TAG} exists "
            "(freeze labels, splits, models and policy thresholds first — CLAUDE.md rule 1)"
        )
