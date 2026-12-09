"""Deterministic policy engine: calibrated category scores → one action, with rule ids and
fixed reason texts (thesis plan, "How a decision is made"):

1. the detector gives a score per category and which modality supports it;
2. each rule checks one category against its threshold (and evidence, uncertain band or
   image/caption disagreement);
3. every rule that fires gives an action; the most severe action wins
   (block > request_review > mask_redact > specific_warning > no_warning, D-066);
   ties keep the rule listed first;
4. the result carries the rule id, the policy version and the rule's fixed reason text.

Same input → same output, always. No model, no randomness, no generated text.
Policy off → the model-only baseline from the same file (D-043).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ppc.policy.schema import SEVERITY, Action, Evidence, Policy, Rule


class CategoryScore(BaseModel):
    category: str
    score: float = Field(ge=0, le=1)
    evidence: Evidence
    score_image: float | None = Field(default=None, ge=0, le=1)
    score_text: float | None = Field(default=None, ge=0, le=1)


class FindingDecision(BaseModel):
    category: str
    score: float
    evidence: Evidence
    action: Action
    rule_id: str | None = None
    reason: str | None = None


class Decision(BaseModel):
    action: Action
    policy_on: bool
    policy_version: str
    findings: list[FindingDecision]


def matches(rule: Rule, s: CategoryScore) -> bool:
    w = rule.when
    if rule.category != s.category or s.evidence not in w.evidence:
        return False
    if s.score < w.score_at_least:
        return False
    if w.score_below is not None and s.score >= w.score_below:
        return False
    if w.disagreement_at_least is not None:
        if s.score_image is None or s.score_text is None:
            return False
        if abs(s.score_image - s.score_text) < w.disagreement_at_least:
            return False
    return True


def decide(policy: Policy, scores: list[CategoryScore], policy_on: bool = True) -> Decision:
    unknown = sorted({s.category for s in scores} - set(policy.categories))
    if unknown:
        raise ValueError(f"categories not in policy {policy.version}: {unknown}")
    findings: list[FindingDecision] = []
    for s in scores:
        if not policy_on:
            act: Action = (
                "specific_warning" if s.score >= policy.baseline.warn_at_least else "no_warning"
            )
            findings.append(
                FindingDecision(category=s.category, score=s.score, evidence=s.evidence, action=act)
            )
            continue
        fired: Rule | None = None
        for r in policy.rules:  # file order breaks ties: deterministic
            if matches(r, s) and (fired is None or SEVERITY[r.action] > SEVERITY[fired.action]):
                fired = r
        findings.append(
            FindingDecision(
                category=s.category,
                score=s.score,
                evidence=s.evidence,
                action=fired.action if fired else "no_warning",
                rule_id=fired.id if fired else None,
                reason=fired.reason if fired else None,
            )
        )
    action = max((f.action for f in findings), key=SEVERITY.__getitem__, default="no_warning")
    return Decision(
        action=action,
        policy_on=policy_on,
        policy_version=policy.version if policy_on else "off",
        findings=findings,
    )
