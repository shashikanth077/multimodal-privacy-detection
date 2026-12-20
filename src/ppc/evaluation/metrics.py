"""Multi-label metrics in plain NumPy (Phase 2 pilot and validation; Phase 5 test reuse it).

Conventions:
- y_true, y_score: arrays of shape (n_items, n_categories); y_true in {0, 1}.
- A category with no positives has undefined recall/AP: reported as None and left out of
  macro averages (and the number left out is reported), never silently counted as 0.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def _safe_div(a: float, b: float) -> float | None:
    return None if b == 0 else a / b


def per_category(y_true: np.ndarray, y_pred: np.ndarray, categories: Sequence[str]) -> dict:
    out = {}
    for j, c in enumerate(categories):
        t, p = y_true[:, j].astype(bool), y_pred[:, j].astype(bool)
        tp, fp, fn = int((t & p).sum()), int((~t & p).sum()), int((t & ~p).sum())
        tn = int((~t & ~p).sum())
        prec, rec = _safe_div(tp, tp + fp), _safe_div(tp, tp + fn)
        f1 = (
            None
            if prec is None or rec is None or prec + rec == 0
            else 2 * prec * rec / (prec + rec)
        )
        if rec is not None and prec is None:  # positives exist, nothing predicted
            prec, f1 = 0.0, 0.0
        if rec is not None and f1 is None:
            f1 = 0.0
        out[c] = {
            "support": int(t.sum()),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            # accuracy is dominated by the many negatives of a rare category: read it next to
            # P/R/F1, never alone (user plan 2026-12-20)
            "accuracy": _safe_div(tp + tn, tp + fp + fn + tn),
            "false_positive_rate": _safe_div(fp, fp + tn),
            "precision": prec,
            "recall": rec,
            "f1": f1,
        }
    return out


def average_precision(t: np.ndarray, s: np.ndarray) -> float | None:
    """Area under the precision-recall curve (step-wise, as in information retrieval)."""
    t = t.astype(bool)
    n_pos = int(t.sum())
    if n_pos == 0:
        return None
    order = np.argsort(-s, kind="stable")
    hits = t[order]
    cum_tp = np.cumsum(hits)
    precision_at_k = cum_tp / np.arange(1, len(hits) + 1)
    return float((precision_at_k * hits).sum() / n_pos)


def summarise(
    y_true: np.ndarray, y_score: np.ndarray, categories: Sequence[str], threshold: float = 0.5
) -> dict:
    y_true = np.asarray(y_true)
    y_score = np.asarray(y_score, dtype=float)
    if y_true.shape != y_score.shape or y_true.shape[1] != len(categories):
        raise ValueError("y_true, y_score and categories must agree in shape")
    pc = per_category(y_true, y_score >= threshold, categories)
    for j, c in enumerate(categories):
        pc[c]["ap"] = average_precision(y_true[:, j], y_score[:, j])
    defined = [c for c in categories if pc[c]["support"] > 0]
    f1s = [pc[c]["f1"] for c in defined]
    aps = [pc[c]["ap"] for c in defined]
    pred = y_score >= threshold
    tp = int((y_true.astype(bool) & pred).sum())
    fp = int((~y_true.astype(bool) & pred).sum())
    fn = int((y_true.astype(bool) & ~pred).sum())
    micro_p, micro_r = _safe_div(tp, tp + fp), _safe_div(tp, tp + fn)
    micro_f1 = None if not micro_p or not micro_r else 2 * micro_p * micro_r / (micro_p + micro_r)
    return {
        "n_items": int(y_true.shape[0]),
        "threshold": threshold,
        "macro_f1": float(np.mean(f1s)) if f1s else None,
        "macro_ap": float(np.mean(aps)) if aps else None,
        "micro_f1": micro_f1,
        "categories_without_positives": [c for c in categories if c not in defined],
        "per_category": pc,
    }


def ece(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error with equal-width bins (binary)."""
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(total)
