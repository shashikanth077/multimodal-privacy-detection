"""Bootstrap confidence intervals and paired comparisons (Phase 5; D-053, D-054).

- Resampling unit = the split group (person for PRISM, image for FineViP, scenario for the
  scenario set): posts of one person are never treated as independent (cluster bootstrap).
- `ci`: percentile interval of one metric (default 2,000 resamples, 95%).
- `paired`: the difference metric(B) - metric(A) on the *same* resample for both systems, so
  the interval reflects the comparison and not two independent noises (RQ2, RQ3 on vs off).
  Two-sided bootstrap p-value = 2 * min(share of differences <= 0, share >= 0), capped at 1.
- `holm`: Holm-Bonferroni adjustment over a family of comparisons.

Resamples where a metric is undefined (e.g. no positives drawn) are dropped and counted;
an interval from fewer than 90% valid resamples is flagged `unstable`.
Phase page: docs/phases/phase-05-evaluation.html (step 5.2).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence

import numpy as np

N_BOOT = 2000
ALPHA = 0.05
MIN_VALID = 0.9

Metric = Callable[[np.ndarray], float | None]  # index array → value (None if undefined)


def resamples(groups: Sequence, n_boot: int = N_BOOT, seed: int = 0) -> Iterator[np.ndarray]:
    """Item-index arrays of cluster-bootstrap resamples (groups drawn with replacement)."""
    groups = np.asarray(groups)
    uniq, inverse = np.unique(groups, return_inverse=True)
    members = [np.flatnonzero(inverse == g) for g in range(len(uniq))]
    rng = np.random.default_rng(seed)
    for _ in range(n_boot):
        drawn = rng.integers(0, len(uniq), size=len(uniq))
        yield np.concatenate([members[g] for g in drawn])


def _interval(values: list[float], alpha: float) -> tuple[float, float]:
    lo, hi = np.quantile(np.asarray(values), [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)


def ci(
    metric: Metric,
    groups: Sequence,
    n_boot: int = N_BOOT,
    seed: int = 0,
    alpha: float = ALPHA,
) -> dict:
    full = np.arange(len(groups))
    est = metric(full)
    vals = [v for idx in resamples(groups, n_boot, seed) if (v := metric(idx)) is not None]
    out = {"estimate": est, "n_boot": n_boot, "n_valid": len(vals), "alpha": alpha}
    if est is None or not vals:
        return {**out, "low": None, "high": None, "unstable": True}
    lo, hi = _interval(vals, alpha)
    return {**out, "low": lo, "high": hi, "unstable": len(vals) < MIN_VALID * n_boot}


def paired(
    metric_a: Metric,
    metric_b: Metric,
    groups: Sequence,
    n_boot: int = N_BOOT,
    seed: int = 0,
    alpha: float = ALPHA,
) -> dict:
    """Difference B - A with a paired cluster bootstrap (both systems see the same resample)."""
    full = np.arange(len(groups))
    a, b = metric_a(full), metric_b(full)
    est = None if a is None or b is None else b - a
    diffs = []
    for idx in resamples(groups, n_boot, seed):
        va, vb = metric_a(idx), metric_b(idx)
        if va is not None and vb is not None:
            diffs.append(vb - va)
    out = {"a": a, "b": b, "difference": est, "n_boot": n_boot, "n_valid": len(diffs)}
    if est is None or not diffs:
        return {**out, "low": None, "high": None, "p_value": None, "unstable": True}
    d = np.asarray(diffs)
    p = min(1.0, 2 * min(float((d <= 0).mean()), float((d >= 0).mean())))
    lo, hi = _interval(diffs, alpha)
    return {
        **out,
        "low": lo,
        "high": hi,
        "p_value": p,
        "unstable": len(diffs) < MIN_VALID * n_boot,
    }


def holm(p_values: Mapping[str, float | None]) -> dict[str, float | None]:
    """Holm-Bonferroni adjusted p-values (monotone); None stays None and is not counted."""
    known = sorted(((p, k) for k, p in p_values.items() if p is not None))
    m = len(known)
    adjusted: dict[str, float | None] = {k: None for k in p_values}
    running = 0.0
    for i, (p, k) in enumerate(known):
        running = max(running, min(1.0, (m - i) * p))
        adjusted[k] = running
    return adjusted


def mcnemar(a_correct: Sequence[bool], b_correct: Sequence[bool]) -> dict:
    """Exact McNemar test for two systems judged on the same items (D-094e).

    Only discordant items count: b01 = A wrong and B right, b10 = A right and B wrong.
    Two-sided exact binomial p-value on min(b01, b10) with p = 0.5. Items are treated as
    independent, which posts of one person are not, so this is secondary to the paired
    cluster bootstrap; it is reported with the Holm correction of its own family.
    """
    from scipy.stats import binomtest

    a = np.asarray(a_correct, dtype=bool)
    b = np.asarray(b_correct, dtype=bool)
    if a.shape != b.shape:
        raise ValueError("both systems must be judged on the same items")
    b01 = int((~a & b).sum())
    b10 = int((a & ~b).sum())
    n = b01 + b10
    p = None if n == 0 else float(binomtest(min(b01, b10), n, 0.5).pvalue)
    return {"n_items": int(a.size), "a_wrong_b_right": b01, "a_right_b_wrong": b10, "p_value": p}
