"""Threshold selection on the VALIDATION split (Phase 4; RQ4).

- `sweep`: for one category, recall, precision, warning rate and false-warning rate over a
  grid of thresholds — the RQ4 trade-off curve.
- `choose`: the threshold minimising cost = c_miss * missed + c_false * false warnings,
  where a missed high-risk case costs more than a false warning (plan; ratio = D-046).
- `uncertain_band`: for high-risk categories, the lowest threshold that still reaches a
  target recall; scores between it and the chosen threshold go to `request_review`
  (proposal D-047, to confirm with the supervisor).
- optional harmless-image controls (proposal D-084): `share_weights` reweights validation rows
  so harmless posts make up a stated share (validation sets of privacy datasets are mostly
  private, so unweighted counts undercount false warnings), and `max_benign_rate` caps the
  share of harmless validation images that a category's rule (warning or review band) fires
  on. Both default to off, which keeps the D-046/D-047 behaviour exactly. The cap is refused
  when the harmless sample is too small to mean anything (D-086): if it would allow not even
  one harmless image to be flagged, or there are fewer harmless rows than `min_benign`.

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


def share_weights(benign: np.ndarray, target_share: float | None) -> np.ndarray:
    """Per-row weights so that harmless rows make up `target_share` of the total weight.

    Private rows keep weight 1; every harmless row gets the same weight. None → all ones.
    """
    benign = np.asarray(benign).astype(bool)
    w = np.ones(len(benign))
    if target_share is None:
        return w
    if not 0 < target_share < 1:
        raise ValueError("target_share must be strictly between 0 and 1")
    nb, npv = int(benign.sum()), int((~benign).sum())
    if nb == 0 or npv == 0:
        raise ValueError("share weighting needs both harmless and private validation rows")
    w[benign] = target_share / (1 - target_share) * npv / nb
    return w


def _num(x: float, weighted: bool) -> float | int:
    return round(float(x), 4) if weighted else int(x)


def sweep(
    y: np.ndarray,
    p: np.ndarray,
    grid: Sequence[float] = GRID,
    w: np.ndarray | None = None,
    benign: np.ndarray | None = None,
) -> list[dict]:
    """Trade-off curve. `w` weights rows (None = plain counts); `benign` marks harmless rows
    and adds their warning rate per threshold."""
    y = np.asarray(y).astype(bool)
    p = np.asarray(p, dtype=float)
    weighted = w is not None
    w = np.ones(len(y)) if w is None else np.asarray(w, dtype=float)
    b = None if benign is None else np.asarray(benign).astype(bool)
    pos, neg = float(w[y].sum()), float(w[~y].sum())
    rows = []
    for t in grid:
        flag = p >= t
        tp, fp = float(w[flag & y].sum()), float(w[flag & ~y].sum())
        row = {
            "threshold": float(t),
            "recall": tp / pos if pos else None,
            "precision": tp / (tp + fp) if tp + fp else None,
            "warning_rate": float(w[flag].sum() / w.sum()) if len(flag) else 0.0,
            "false_warning_rate": fp / neg if neg else None,
            "missed": _num(pos - tp, weighted),
            "false_warnings": _num(fp, weighted),
        }
        if b is not None:
            row["benign_warning_rate"] = float(flag[b].mean()) if b.any() else None
        rows.append(row)
    return rows


def _within_cap(row: dict, cap: float | None) -> bool:
    r = row.get("benign_warning_rate")
    return cap is None or r is None or r <= cap


def choose(
    y: np.ndarray,
    p: np.ndarray,
    c_miss: float,
    c_false: float,
    grid: Sequence[float] = GRID,
    w: np.ndarray | None = None,
    benign: np.ndarray | None = None,
    max_benign_rate: float | None = None,
) -> dict:
    """Lowest-cost threshold; ties go to the lower threshold (higher recall).

    With `max_benign_rate`, only thresholds that warn on at most that share of harmless rows
    are eligible; if none is, the highest grid threshold is used and `cap_met` is False.
    """
    rows = sweep(y, p, grid, w, benign)
    ok = [r for r in rows if _within_cap(r, max_benign_rate)]
    pool = ok or [max(rows, key=lambda r: r["threshold"])]
    best = min(
        pool, key=lambda r: (c_miss * r["missed"] + c_false * r["false_warnings"], r["threshold"])
    )
    out = {**best, "cost": round(c_miss * best["missed"] + c_false * best["false_warnings"], 4)}
    if max_benign_rate is not None:
        out["cap_met"] = bool(ok)
    return out


def uncertain_band(
    y: np.ndarray,
    p: np.ndarray,
    upper: float,
    target_recall: float,
    grid: Sequence[float] = GRID,
    w: np.ndarray | None = None,
    benign: np.ndarray | None = None,
    max_benign_rate: float | None = None,
) -> float | None:
    """Highest threshold below `upper` whose recall reaches the target, or None.

    A review band also interrupts the user, so with `max_benign_rate` its lower edge must
    respect the same cap on harmless rows.
    """
    ok = [
        r["threshold"]
        for r in sweep(y, p, grid, w, benign)
        if r["threshold"] < upper
        and r["recall"] is not None
        and r["recall"] >= target_recall
        and _within_cap(r, max_benign_rate)
    ]
    return max(ok) if ok else None


class TooFewHarmless(ValueError):
    """The harmless validation sample is too small for the requested cap (D-086)."""


def check_cap_sample(n_benign: int, max_benign_rate: float, min_benign: int | None) -> None:
    """Refuse a cap that a tiny harmless sample would turn into 'never flag any of them'.

    With 46 harmless images a 2% cap allows 0 of them (1/46 = 2.2%), which pushed v0.2's
    thresholds so high that Minors recall fell from 0.90 to 0.25 (D-086)."""
    if n_benign * max_benign_rate < 1:
        raise TooFewHarmless(
            f"a {max_benign_rate:.1%} cap on {n_benign} harmless validation images allows no "
            "harmless image to be flagged at all; add harmless images (ppc.data.benign) or "
            "raise the cap"
        )
    if min_benign is not None and n_benign < min_benign:
        raise TooFewHarmless(
            f"only {n_benign} harmless validation images; the run config asks for at least "
            f"{min_benign} before the cap is applied (add harmless images with ppc.data.benign)"
        )


def run(
    scores: pd.DataFrame,
    tiers: dict[str, str],
    *,
    benign_col: str | None = None,
    target_benign_share: float | None = None,
    max_benign_rate: float | None = None,
    min_benign: int | None = None,
) -> dict:
    """Thresholds per category on validation scores.

    `benign_col` names a boolean column marking harmless rows; it is needed for
    `target_benign_share` (row weighting) and `max_benign_rate` (cap). Without them the
    result is identical to the plain D-046/D-047 rule.
    """
    splits = set(scores["split"])
    for s in splits:
        guard.assert_split_allowed(s)
    if splits != {"val"}:
        raise ValueError(f"thresholds are fitted on validation only; got splits {sorted(splits)}")
    if (target_benign_share is not None or max_benign_rate is not None) and benign_col is None:
        raise ValueError("harmless-image options need benign_col")
    benign = None if benign_col is None else scores[benign_col].to_numpy().astype(bool)
    if max_benign_rate is not None:
        check_cap_sample(int(benign.sum()), max_benign_rate, min_benign)
    w = None if target_benign_share is None else share_weights(benign, target_benign_share)
    out: dict = {
        "provenance": runtime.provenance(),
        "n_items": len(scores),
        "costs": COSTS,
        "target_recall_high": TARGET_RECALL_HIGH,
        "categories": {},
    }
    if benign is not None:
        out["harmless"] = {
            "n_benign": int(benign.sum()),
            "target_benign_share": target_benign_share,
            "max_benign_rate": max_benign_rate,
            "min_benign": min_benign,
        }
    for cat, tier in sorted(tiers.items()):
        y, p = scores[f"y_{cat}"].to_numpy(), scores[f"p_{cat}"].to_numpy()
        c_miss, c_false = COSTS[tier]
        best = choose(y, p, c_miss, c_false, w=w, benign=benign, max_benign_rate=max_benign_rate)
        band = (
            uncertain_band(
                y,
                p,
                best["threshold"],
                TARGET_RECALL_HIGH,
                w=w,
                benign=benign,
                max_benign_rate=max_benign_rate,
            )
            if tier == "high"
            else None
        )
        out["categories"][cat] = {
            "tier": tier,
            "positives": int(np.asarray(y).sum()),
            "chosen": best,
            "review_from": band,
            "sweep": sweep(y, p, w=w, benign=benign),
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
