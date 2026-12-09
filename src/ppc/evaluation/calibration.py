"""Calibration report (Phase 5): reliability bins, ECE and Brier score per category.

Same equal-width binning as `ppc.evaluation.metrics.ece` (10 bins; D-055) so validation
(Phase 2) and test (Phase 5) numbers are comparable. Categories without positives report
`ece` but are flagged, since a well-calibrated "always low" model is trivially calibrated.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ppc.evaluation.metrics import ece

BINS = 10


def reliability(y: np.ndarray, p: np.ndarray, bins: int = BINS) -> list[dict]:
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    rows = []
    for b in range(bins):
        m = idx == b
        rows.append(
            {
                "low": float(edges[b]),
                "high": float(edges[b + 1]),
                "n": int(m.sum()),
                "mean_score": float(p[m].mean()) if m.any() else None,
                "positive_rate": float(y[m].mean()) if m.any() else None,
            }
        )
    return rows


def brier(y: np.ndarray, p: np.ndarray) -> float:
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    return float(np.mean((p - y) ** 2))


def report(y: np.ndarray, p: np.ndarray, categories: Sequence[str], bins: int = BINS) -> dict:
    per = {}
    for j, c in enumerate(categories):
        per[c] = {
            "ece": ece(y[:, j], p[:, j], bins),
            "brier": brier(y[:, j], p[:, j]),
            "positives": int(np.asarray(y[:, j]).sum()),
            "bins": reliability(y[:, j], p[:, j], bins),
        }
    with_pos = [per[c]["ece"] for c in categories if per[c]["positives"] > 0]
    return {
        "bins": bins,
        "macro_ece": float(np.mean(with_pos)) if with_pos else None,
        "categories_without_positives": [c for c in categories if per[c]["positives"] == 0],
        "per_category": per,
    }
