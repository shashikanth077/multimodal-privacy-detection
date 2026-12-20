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

from ppc.policy.schema import Action, Evidence

Variant = Literal["M1", "M2", "M3", "M4"]
# KW = the caption keyword baseline (D-095): a word list, not a trained model, never one of M1-M4.
ViewDetector = Literal["M1", "M2", "M3", "M4", "KW"]
Input = Literal["image", "caption"]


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


class CategoryResult(BaseModel):
    """Every policy category for this post, not only the warnings (Detection Results, D-067).

    `score` is the detector's calibrated probability; `threshold` is the lowest score at which
    a rule of the served policy can act on this category (or the baseline when the policy is
    off). The final decision is `action`, made by the policy engine — never by the score alone.
    """

    category: str
    risk: Literal["low", "high"]
    score: float = Field(ge=0, le=1)
    detected: bool = Field(description="the detector produced a score for this category")
    evidence: Evidence | None = None
    threshold: float | None = Field(default=None, ge=0, le=1)
    above_threshold: bool
    action: Action
    rule_id: str | None = None


class ModalityView(BaseModel):
    """One modality's answer for the same post (RQ1 view for the user, D-072).

    image = M1 (image only), caption = M2 (caption only), combined = the requested fusion
    detector (M3/M4, default M4). A view the server cannot produce has `available: false` and
    the reason (e.g. the interim model serves M1 only until labels-v1) — it is never faked.
    """

    view: Literal["image", "caption", "combined"]
    detector: ViewDetector
    available: bool
    reason: str | None = None
    action: Action | None = None
    findings: list[Finding] = []
    categories: list[CategoryResult] = []


class AnalyzeResponse(BaseModel):
    action: Action
    policy_on: bool
    policy_version: str
    detector: Variant
    mock: bool = Field(description="true while the detector is the Phase 3 mock")
    model: str | None = Field(default=None, description="served model bundle, null for the mock")
    findings: list[Finding]
    categories: list[CategoryResult] = Field(
        default_factory=list, description="all policy categories with score, threshold, action"
    )
    inputs_checked: list[Input] = Field(
        default_factory=list,
        description="which parts of the post something read: the detector and, while the served "
        "model reads the image only, the caption keyword baseline (D-095)",
    )
    caption_baseline: str | None = Field(
        default=None,
        description="keyword baseline that read the caption (e.g. 'caption-keywords kw-1'); "
        "null when none ran. A word list, not a trained model",
    )
    comparison: list[ModalityView] | None = Field(
        default=None, description="image-only, caption-only and combined views (compare=true)"
    )
    analysis_id: str | None = Field(
        default=None, description="history entry id (metadata only, D-065); null if not saved"
    )


class ErrorResponse(BaseModel):
    detail: str
