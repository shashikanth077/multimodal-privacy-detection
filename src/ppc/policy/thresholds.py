"""Threshold selection on the VALIDATION split (Phase 4; RQ4).

- `sweep`: for one category, recall, precision, warning rate and false-warning rate over a
  grid of thresholds — the RQ4 trade-off curve.
- `choose`: the threshold minimising cost = c_miss * missed + c_false * false warnings,
  where a missed high-risk case costs more than a false warning (plan; ratio = D-046).
- `uncertain_band`: for high-risk categories, the lowest threshold that still reaches a
  target recall; scores between it and the chosen threshold go to `request_review`
  (proposal D-047, to confirm with the supervisor).

Inputs are calibrated validation scores (Phase 2). Any row from another split is refused:
thresholds are never fitted on test (CLAUDE.md rule 1). The chosen values are written to
results/p4/thresholds.json; policy/rules.yaml must use exactly these values before the
policy-v1.0 freeze.

  python -m ppc.policy.thresholds --scores results/p2/val_scores.parquet \
      --tiers data/label_mapping.csv --out results/p4/thresholds.json
Scores file: one row per validation item with `split`, and per category `y_<cat>`, `p_<cat>`.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from ppc import guard, runtime

GRID = np.round(np.arange(0.05, 0.951, 0.01), 2)
COSTS = {"high": (5.0, 1.0), "low": (1.0, 1.0)}  # (miss, false warning) — proposal D-046
TARGET_RECALL_HIGH = 0.95  # uncertain-band lower edge — proposal D-047


def sweep(y: np.ndarray, p: np.ndarray, grid: Sequence[float] = GRID) -> list[dict]:
    y = np.asarray(y).astype(bool)
    p = np.asarray(p, dtype=float)
    pos, neg = int(y.sum()), int((~y).sum())
    rows = []
    for t in grid:
        flag = p >= t
        tp, fp = int((flag & y).sum()), int((flag & ~y).sum())
        rows.append(
            {
                "threshold": float(t),
                "recall": tp / pos if pos else None,
                "precision": tp / (tp + fp) if tp + fp else None,
                "warning_rate": float(flag.mean()) if len(flag) else 0.0,
                "false_warning_rate": fp / neg if neg else None,
                "missed": pos - tp,
                "false_warnings": fp,
            }
        )
    return rows


def choose(
    y: np.ndarray, p: np.ndarray, c_miss: float, c_false: float, grid: Sequence[float] = GRID
) -> dict:
    """Lowest-cost threshold; ties go to the lower threshold (higher recall)."""
    rows = sweep(y, p, grid)
    best = min(
        rows, key=lambda r: (c_miss * r["missed"] + c_false * r["false_warnings"], r["threshold"])
    )
    return {**best, "cost": c_miss * best["missed"] + c_false * best["false_warnings"]}


def uncertain_band(
    y: np.ndarray, p: np.ndarray, upper: float, target_recall: float, grid: Sequence[float] = GRID
) -> float | None:
    """Highest threshold below `upper` whose recall reaches the target, or None."""
    ok = [
        r["threshold"]
        for r in sweep(y, p, grid)
        if r["threshold"] < upper and r["recall"] is not None and r["recall"] >= target_recall
    ]
    return max(ok) if ok else None


def run(scores: pd.DataFrame, tiers: dict[str, str]) -> dict:
    splits = set(scores["split"])
    for s in splits:
        guard.assert_split_allowed(s)
    if splits != {"val"}:
        raise ValueError(f"thresholds are fitted on validation only; got splits {sorted(splits)}")
    out: dict = {
        "provenance": runtime.provenance(),
        "n_items": len(scores),
        "costs": COSTS,
        "target_recall_high": TARGET_RECALL_HIGH,
        "categories": {},
    }
    for cat, tier in sorted(tiers.items()):
        y, p = scores[f"y_{cat}"].to_numpy(), scores[f"p_{cat}"].to_numpy()
        c_miss, c_false = COSTS[tier]
        best = choose(y, p, c_miss, c_false)
        band = (
            uncertain_band(y, p, best["threshold"], TARGET_RECALL_HIGH) if tier == "high" else None
        )
        out["categories"][cat] = {
            "tier": tier,
            "positives": int(np.asarray(y).sum()),
            "chosen": best,
            "review_from": band,
            "sweep": sweep(y, p),
        }
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scores", required=True)
    ap.add_argument("--tiers", default="data/label_mapping.csv")
    ap.add_argument("--out", default="results/p4/thresholds.json")
    a = ap.parse_args(argv)
    from ppc.labels.mapping import MappingTable

    res = run(pd.read_parquet(a.scores), MappingTable.load(a.tiers).tiers)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    for c, v in res["categories"].items():
        t, band = v["chosen"]["threshold"], v["review_from"]
        print(f"{c:30s} {v['tier']:4s} t={t:.2f} review_from={band}")


if __name__ == "__main__":
    main()
