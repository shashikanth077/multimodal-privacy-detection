"""API contract for POST /analyze (Phase 3). The web app's TypeScript types mirror this file;
`scripts/export_contract.py` writes the JSON schema the front-end test checks against.

The contract is fixed early so the front-end can run on the mock detector while the real
models are built (plan: "Draft API contract"). Field meanings:
- score: calibrated probability in [0, 1] (Phase 2); shown as a word, number on hover
- evidence: which input supports the finding — image, caption or both
- image_region: normalised box (0..1) on the image, or null
- caption_spans: character offsets [start, end) in the caption
- rule_id / reason: the policy rule that fired and its fixed reason text; null when the
  policy is switched off (model-only baseline for RQ3)
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Action = Literal["no_warning", "specific_warning", "request_review"]
Evidence = Literal["image", "caption", "both"]
Variant = Literal["M1", "M2", "M3", "M4"]


class Region(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


class Span(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Finding(BaseModel):
    category: str
    score: float = Field(ge=0, le=1)
    evidence: Evidence
    image_region: Region | None = None
    caption_spans: list[Span] = []
    rule_id: str | None = None
    reason: str | None = None


class AnalyzeResponse(BaseModel):
    action: Action
    policy_on: bool
    policy_version: str
    detector: Variant
    mock: bool = Field(description="true while the detector is the Phase 3 mock")
    model: str | None = Field(default=None, description="served model bundle, null for the mock")
    findings: list[Finding]


class ErrorResponse(BaseModel):
    detail: str
