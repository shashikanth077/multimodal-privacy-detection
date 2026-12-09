"""Per-category view of one decision (D-067): every category of the served policy, with the
detector score, the lowest threshold at which a rule can act on it, and the action the policy
engine gave it. Used by /analyze (mock and model) and /policy/simulate.

The threshold shown is read from the policy file (rule 4), never typed in code: with the policy
on, it is the lowest `score_at_least` among the category's rules; with the policy off, the
model-only baseline (D-043). The action always comes from the engine, not from score ≥ threshold
(a rule may also need a modality or sit in an uncertain band).
"""

from __future__ import annotations

from ppc.api.schemas import CategoryResult
from ppc.policy.engine import CategoryScore, Decision
from ppc.policy.schema import Policy


def threshold_for(policy: Policy, category: str, policy_on: bool) -> float | None:
    if not policy_on:
        return policy.baseline.warn_at_least
    lows = [r.when.score_at_least for r in policy.rules if r.category == category]
    return min(lows) if lows else None


def category_results(
    policy: Policy, scores: list[CategoryScore], decision: Decision
) -> list[CategoryResult]:
    by_cat = {s.category: s for s in scores}
    fd = {f.category: f for f in decision.findings}
    out = []
    for cat, risk in policy.categories.items():
        s, f = by_cat.get(cat), fd.get(cat)
        thr = threshold_for(policy, cat, decision.policy_on)
        score = s.score if s else 0.0
        out.append(
            CategoryResult(
                category=cat,
                risk=risk,
                score=score,
                detected=s is not None,
                evidence=s.evidence if s else None,
                threshold=thr,
                above_threshold=s is not None and thr is not None and score >= thr,
                action=f.action if f else "no_warning",
                rule_id=f.rule_id if f else None,
            )
        )
    return sorted(out, key=lambda c: (-c.score, c.category))
