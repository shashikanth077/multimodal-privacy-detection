"""Write a policy file from chosen thresholds (no threshold typed by hand, rule 5).

For every category: a `specific_warning` rule at the chosen threshold; for high-risk
categories with an uncertain band (D-047), a `request_review` rule from `review_from` up to
the threshold. Tiers and reason texts come from a config; thresholds from
results/…/thresholds.json (validation only).
"""

from __future__ import annotations

from pathlib import Path

import yaml

from ppc.policy.schema import Policy


def build(thresholds: dict, config: dict, version: str, status: str) -> dict:
    cats = config["categories"]
    rules, n = [], 1
    for cat in sorted(thresholds["categories"]):
        t = thresholds["categories"][cat]
        tier, reason = cats[cat]["tier"], cats[cat]["reason"]
        thr = round(float(t["chosen"]["threshold"]), 2)
        rules.append(
            {
                "id": f"I{n:02d}",
                "category": cat,
                "risk": tier,
                "when": {"score_at_least": thr},
                "action": "specific_warning",
                "reason": reason,
                "source": config["source"],
            }
        )
        n += 1
        band = t.get("review_from")
        if tier == "high" and band is not None and band < thr:
            rules.append(
                {
                    "id": f"I{n:02d}",
                    "category": cat,
                    "risk": tier,
                    "when": {"score_at_least": round(float(band), 2), "score_below": thr},
                    "action": "request_review",
                    "reason": reason,
                    "source": config["source"] + "; uncertain band (D-047)",
                }
            )
            n += 1
    doc = {
        "version": version,
        "status": status,
        "categories": {c: cats[c]["tier"] for c in sorted(thresholds["categories"])},
        "baseline": {"warn_at_least": 0.5},
        "rules": rules,
    }
    Policy.model_validate(doc)  # refuse to write an invalid policy
    return doc


def write(doc: dict, path: Path, header: str) -> None:
    path.write_text(header + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))
