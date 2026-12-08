"""Deterministic MOCK detector and policy stub (Phase 3, D-041).

Lets the web app and the end-to-end test run before any model exists. Everything here is a
placeholder, flagged with `mock: true` in every response:
- caption findings come from keyword patterns (with character spans);
- the "image detector" derives at most one finding from a CRC32 of the image bytes, held in
  memory only — never logged, stored or returned;
- the policy stub reads policy/rules.mock.yaml; the most severe action wins.
Variants mimic the real models' inputs: M1 sees only the image, M2 only the caption,
M3/M4 both. Policy off = model-only baseline: warn if any score >= 0.5 (RQ3 comparison).
"""

from __future__ import annotations

import re
import zlib
from functools import lru_cache
from pathlib import Path

import yaml

from ppc.api.schemas import AnalyzeResponse, Finding, Region, Span

RULES_PATH = Path(__file__).resolve().parents[3] / "policy" / "rules.mock.yaml"
SEVERITY = {"no_warning": 0, "specific_warning": 1, "request_review": 2}

CAPTION_PATTERNS: dict[str, str] = {  # placeholders until D-006
    "address_or_identifier": r"\b(address|street|apartment|live at|passport|id card|licen[cs]e)\b",
    "health": r"\b(hospital|diagnos\w*|medication|insulin|therapy|chemo)\b",
    "minors": r"\b(my (son|daughter|kid|kids)|first day of school|kindergarten)\b",
    "religion": r"\b(church|mosque|temple|synagogue|prayer)\b",
    "financial": r"\b(salary|bank|credit card|paycheck|loan)\b",
}
IMAGE_CATEGORIES = ["address_or_identifier", "minors", "health"]


@lru_cache(maxsize=1)
def load_rules() -> dict:
    return yaml.safe_load(RULES_PATH.read_text())


def caption_findings(caption: str) -> list[Finding]:
    out = []
    for cat, pat in CAPTION_PATTERNS.items():
        spans = [Span(start=m.start(), end=m.end()) for m in re.finditer(pat, caption, re.I)]
        if spans:
            score = min(0.95, 0.55 + 0.15 * len(spans))
            out.append(
                Finding(
                    category=cat, score=round(score, 2), evidence="caption", caption_spans=spans
                )
            )
    return out


def image_findings(image: bytes) -> list[Finding]:
    h = zlib.crc32(image)
    if h % 3 == 0:  # about one image in three gets a mock finding
        return []
    cat = IMAGE_CATEGORIES[h % len(IMAGE_CATEGORIES)]
    x, y = (h >> 8) % 60 / 100, (h >> 16) % 60 / 100
    region = Region(x=x, y=y, w=0.3, h=0.25)
    return [
        Finding(
            category=cat,
            score=round(0.6 + (h >> 4) % 35 / 100, 2),
            evidence="image",
            image_region=region,
        )
    ]


def merge(img: list[Finding], cap: list[Finding]) -> list[Finding]:
    by_cat: dict[str, Finding] = {f.category: f for f in img}
    for f in cap:
        if f.category in by_cat:
            g = by_cat[f.category]
            by_cat[f.category] = Finding(
                category=f.category,
                score=max(f.score, g.score),
                evidence="both",
                image_region=g.image_region,
                caption_spans=f.caption_spans,
            )
        else:
            by_cat[f.category] = f
    return sorted(by_cat.values(), key=lambda f: -f.score)


def apply_policy(findings: list[Finding], policy_on: bool) -> tuple[str, list[Finding]]:
    if not policy_on:
        action = "specific_warning" if any(f.score >= 0.5 for f in findings) else "no_warning"
        return action, findings
    action, out = "no_warning", []
    for f in findings:
        fired = None
        for r in load_rules()["rules"]:
            w = r["when"]
            matches = (
                r["category"] == f.category
                and f.score >= w["score_at_least"]
                and f.evidence in w.get("evidence", ["image", "caption", "both"])
            )
            if matches and (fired is None or SEVERITY[r["action"]] > SEVERITY[fired["action"]]):
                fired = r
        if fired:
            f = f.model_copy(update={"rule_id": fired["id"], "reason": fired["reason"]})
            if SEVERITY[fired["action"]] > SEVERITY[action]:
                action = fired["action"]
        out.append(f)
    return action, out


def analyze(image: bytes, caption: str, variant: str, policy_on: bool) -> AnalyzeResponse:
    img = image_findings(image) if variant in ("M1", "M3", "M4") else []
    cap = caption_findings(caption) if variant in ("M2", "M3", "M4") else []
    action, findings = apply_policy(merge(img, cap), policy_on)
    return AnalyzeResponse(
        action=action,
        policy_on=policy_on,
        policy_version=load_rules()["version"] if policy_on else "off",
        detector=variant,
        mock=True,
        findings=findings,
    )
