"""Policy file schema (pydantic v2). A policy is invalid unless every rule is traceable:
category with its risk tier, a threshold, an action, a fixed reason text and a source.

Design rules from the thesis plan, enforced here:
- each rule checks one category against a threshold, optionally a modality (evidence) and an
  upper bound (the "uncertain band") or an image/caption disagreement;
- `request_review` is only allowed for high-risk categories or for disagreement rules;
- the thesis uses three actions (THESIS_ACTIONS): no_warning < specific_warning < request_review.
  The schema also accepts mask_redact and block (D-066, kept in code only); every policy file in
  policy/ uses the three thesis actions (D-071, checked by a test). `block` is only allowed for
  high-risk categories and never inside an uncertain band;
- a category has exactly one risk tier (from the label scheme, D-006 / D-023);
- the "policy off" baseline threshold lives in the file too (D-043), never in code.

Export the JSON schema: uv run python -m ppc.policy.schema > policy/schema.json
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

Action = Literal["no_warning", "specific_warning", "mask_redact", "request_review", "block"]
Evidence = Literal["image", "caption", "both"]
Risk = Literal["low", "high"]
SEVERITY: dict[str, int] = {
    "no_warning": 0,
    "specific_warning": 1,
    "mask_redact": 2,
    "request_review": 3,
    "block": 4,
}
ACTIONS: tuple[str, ...] = tuple(SEVERITY)
THESIS_ACTIONS: tuple[str, ...] = ("no_warning", "specific_warning", "request_review")
ALL_EVIDENCE: tuple[Evidence, ...] = ("image", "caption", "both")


class Condition(BaseModel):
    score_at_least: float = Field(ge=0, le=1)
    score_below: float | None = Field(
        default=None, gt=0, le=1, description="uncertain band upper bound"
    )
    evidence: list[Evidence] = Field(default_factory=lambda: list(ALL_EVIDENCE))
    disagreement_at_least: float | None = Field(
        default=None, gt=0, le=1, description="|image score - caption score| must reach this"
    )

    @model_validator(mode="after")
    def _band(self) -> Condition:
        if self.score_below is not None and self.score_below <= self.score_at_least:
            raise ValueError("score_below must be greater than score_at_least")
        if not self.evidence:
            raise ValueError("evidence must list at least one of image, caption, both")
        return self


class Rule(BaseModel):
    id: str = Field(pattern=r"^[A-Z][0-9]{2,3}$")
    category: str
    risk: Risk
    when: Condition
    action: Action
    reason: str = Field(min_length=10)
    source: str = Field(min_length=3, description="e.g. 'Tsaprazlis et al. (2026), PII tier'")

    @model_validator(mode="after")
    def _review_only_when_justified(self) -> Rule:
        if (
            self.action == "request_review"
            and self.risk != "high"
            and self.when.disagreement_at_least is None
        ):
            raise ValueError(
                f"{self.id}: request_review needs a high-risk category or a "
                "disagreement condition (plan design rule)"
            )
        if self.action == "block" and self.risk != "high":
            raise ValueError(f"{self.id}: block is only allowed for high-risk categories (D-066)")
        if self.action == "block" and self.when.score_below is not None:
            raise ValueError(f"{self.id}: block must not sit in an uncertain band (D-066)")
        if self.action == "no_warning":
            raise ValueError(f"{self.id}: a rule must produce a warning or a review")
        return self


class Baseline(BaseModel):
    """Model-only comparison for RQ3 (policy switched off)."""

    warn_at_least: float = Field(ge=0, le=1)


class Policy(BaseModel):
    version: str
    status: Literal["mock", "interim", "draft", "frozen"]
    categories: dict[str, Risk]
    baseline: Baseline
    rules: list[Rule]
    caption_baseline: str | None = Field(
        default=None,
        description="repo-relative keyword list the API runs on the caption while the served "
        "model reads the image only (interim demo, D-095); never set in policy/rules.yaml",
    )

    @model_validator(mode="after")
    def _consistent(self) -> Policy:
        ids = [r.id for r in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("rule ids must be unique")
        for r in self.rules:
            if r.category not in self.categories:
                raise ValueError(f"{r.id}: unknown category {r.category!r}")
            if self.categories[r.category] != r.risk:
                raise ValueError(
                    f"{r.id}: risk {r.risk!r} differs from the category tier "
                    f"{self.categories[r.category]!r}"
                )
        if self.caption_baseline and self.status not in ("mock", "interim"):
            raise ValueError(
                "only a mock or interim policy may use the caption keyword baseline (D-095)"
            )
        return self

    @classmethod
    def load(cls, path: str | Path) -> Policy:
        return cls.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


if __name__ == "__main__":
    print(json.dumps(Policy.model_json_schema(), indent=2, sort_keys=True))
