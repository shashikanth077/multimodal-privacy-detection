"""Calibrate M1, M2, M4 and build M3 (late fusion) on VALIDATION only — D-093.

  python -m ppc.models.calibrate            # every model x seed from the config

Per model x seed x category:
- candidates: temperature scaling (one T on the logit, keeps the ranking) and isotonic
  regression (monotone, flexible; only with >= `min_positives_isotonic` val positives);
- choice: grouped K-fold cross-validation inside val (groups = persons, so a person's posts
  never sit on both sides), lower out-of-fold ECE wins, ties go to temperature; the winner is
  then fitted on the whole val split;
- reported: ECE and Brier before calibration, out-of-fold (honest) and in-sample after.
M3 per seed and category: p = w * p_M1 + (1 - w) * p_M2 on calibrated scores. Candidates are
the plain average (w = 0.5) and a weight fitted on val; person-grouped CV inside val decides
between them (`fusion_weight`; train predictions are not used because the heads were fitted
on those posts). M3 is not recalibrated (a weighted mean of calibrated
scores stays close to calibrated; its ECE is reported).
Output: results/p2/calibration/<M>_seed<k>.json + DONE. The test split is never loaded.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import GroupKFold

from ppc import runtime
from ppc.evaluation.calibration import brier
from ppc.evaluation.metrics import ece
from ppc.models import config as mconfig
from ppc.models import train as mtrain
from ppc.models.heads import Head, bce, sigmoid

EPS = 1e-6
TEMPERATURE_LOG_BOUND = 4.0  # T searched in [e^-4, e^4]; a fitted T at the bound is reported


# ----------------------------------------------------------------------------- calibrators
def fit_temperature(z: np.ndarray, y: np.ndarray, bound: float = TEMPERATURE_LOG_BOUND) -> dict:
    def loss(log_t: float) -> float:
        return bce(y, z / np.exp(log_t))

    r = minimize_scalar(loss, bounds=(-bound, bound), method="bounded")
    return {"method": "temperature", "T": float(np.exp(r.x))}


def fit_isotonic(z: np.ndarray, y: np.ndarray) -> dict:
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(sigmoid(z), y)
    return {
        "method": "isotonic",
        "x": [float(v) for v in iso.X_thresholds_],
        "y": [float(v) for v in iso.y_thresholds_],
    }


FIT = {"temperature": fit_temperature, "isotonic": fit_isotonic}


def apply(params: dict, z: np.ndarray) -> np.ndarray:
    if params["method"] == "temperature":
        p = sigmoid(z / params["T"])
    elif params["method"] == "isotonic":
        p = np.interp(sigmoid(z), params["x"], params["y"])
    else:
        raise ValueError(f"unknown calibration method {params['method']!r}")
    return np.clip(p, EPS, 1 - EPS)


def apply_all(cal: dict, z: np.ndarray, categories: Sequence[str]) -> np.ndarray:
    return np.stack(
        [apply(cal["categories"][c]["params"], z[:, j]) for j, c in enumerate(categories)], 1
    )


def oof_ece(
    method: str, z: np.ndarray, y: np.ndarray, groups: np.ndarray, folds: int, bins: int
) -> float | None:
    n_groups = len(set(groups))
    k = min(folds, n_groups)
    if k < 2:
        return None
    oof = np.empty_like(z, dtype=float)
    for tr, te in GroupKFold(n_splits=k).split(z, y, groups):
        if y[tr].sum() == 0:
            oof[te] = sigmoid(z[te])
            continue
        oof[te] = apply(FIT[method](z[tr], y[tr]), z[te])
    return float(ece(y, oof, bins))


def choose(z: np.ndarray, y: np.ndarray, groups: np.ndarray, cc: dict) -> dict:
    pos = int(y.sum())
    methods = [m for m in cc["methods"] if m != "isotonic" or pos >= cc["min_positives_isotonic"]]
    cv = {m: oof_ece(m, z, y, groups, cc["folds"], cc["ece_bins"]) for m in methods}
    if pos == 0:
        chosen = {"method": "temperature", "T": 1.0}
        why = "no validation positives: identity temperature"
    else:
        valid = {m: v for m, v in cv.items() if v is not None}
        order = sorted(valid, key=lambda m: (round(valid[m], 9), m != "temperature"))
        name = order[0] if order else "temperature"
        chosen = FIT[name](z, y)
        why = "lowest out-of-fold ECE (ties: temperature)"
    p0, p1 = sigmoid(z), apply(chosen, z)
    return {
        "positives": pos,
        "params": chosen,
        "why": why,
        "cv_ece": cv,
        "val": {
            "ece_before": float(ece(y, p0, cc["ece_bins"])),
            "ece_after_in_sample": float(ece(y, p1, cc["ece_bins"])),
            "brier_before": float(brier(y, p0)),
            "brier_after_in_sample": float(brier(y, p1)),
        },
    }


# ----------------------------------------------------------------------------- late fusion
def logloss(y: np.ndarray, p: np.ndarray) -> float:
    p = np.clip(p, EPS, 1 - EPS)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def _best_w(y: np.ndarray, p1: np.ndarray, p2: np.ndarray, grid: np.ndarray) -> float:
    return float(min(grid, key=lambda w: logloss(y, w * p1 + (1 - w) * p2)))


def fusion_weight(
    y: np.ndarray, p1: np.ndarray, p2: np.ndarray, groups: np.ndarray, step: float, folds: int
) -> dict:
    """Late-fusion weight on VALIDATION with person-grouped CV (review of D-093).

    Train-set predictions are not used: the heads were fitted on those posts, so a weight
    fitted there favours whichever head overfits more. Two strategies are compared out of
    fold inside val: the plain average (w = 0.5) and a weight fitted on the other folds; the
    lower pooled out-of-fold log-loss wins, ties go to the average. The winning strategy is
    then applied to all of val (the fitted weight refitted on all of val).
    """
    grid = np.round(np.arange(0.0, 1.0 + 1e-9, step), 6)
    w_val = _best_w(y, p1, p2, grid)
    k = min(folds, len(set(groups)))
    oof = {"average": np.empty(len(y)), "val_fitted": np.empty(len(y))}
    fold_w = []
    if k >= 2:
        for tr, te in GroupKFold(n_splits=k).split(p1, y, groups):
            w = _best_w(y[tr], p1[tr], p2[tr], grid)
            fold_w.append(w)
            oof["average"][te] = 0.5 * p1[te] + 0.5 * p2[te]
            oof["val_fitted"][te] = w * p1[te] + (1 - w) * p2[te]
        cv = {name: logloss(y, v) for name, v in oof.items()}
        pick = min(cv, key=lambda n: (round(cv[n], 9), n != "average"))
    else:
        cv, pick = {}, "average"
    cands = {"average": 0.5, "val_fitted": w_val}
    return {
        "w_image": cands[pick],
        "chosen": pick,
        "candidates": cands,
        "cv_logloss": cv,
        "fold_weights": fold_w,
    }


# ----------------------------------------------------------------------------- run
def _write(out: Path, name: str, seed: int, doc: dict) -> None:
    (out / "calibration").mkdir(parents=True, exist_ok=True)
    (out / "calibration" / f"{name}_seed{seed}.json").write_text(json.dumps(doc, indent=2) + "\n")


def run(cfg: dict) -> dict:
    ds = mtrain.load_data(cfg)
    va = ds.subset("val")
    out, cc, cats = Path(cfg["out"]), cfg["calibration"], ds.categories
    probs: dict[tuple[str, int, str], np.ndarray] = {}
    summary: dict = {}
    for name in mconfig.head_models(cfg):
        spec = cfg["models"][name]
        for seed in cfg["seeds"]:
            head = Head.load(Path(cfg["checkpoints"]) / f"{name}_seed{seed}.npz")
            z_va = head.logits(va.x(spec["inputs"]))
            per = {c: choose(z_va[:, j], va.y[:, j], va.groups, cc) for j, c in enumerate(cats)}
            doc = {
                "model": name,
                "seed": seed,
                "split": "val",
                "n_val": len(va.ids),
                "manifest_sha256": ds.manifest_sha256,
                "categories": per,
                "calibration_config": cc,
                "overrides": cfg["overrides"],
                "provenance": runtime.provenance(),
            }
            _write(out, name, seed, doc)
            probs[(name, seed, "val")] = apply_all(doc, z_va, cats)
            summary[f"{name}_seed{seed}"] = {c: v["params"]["method"] for c, v in per.items()}
    for name in mconfig.late_models(cfg):
        a, b = cfg["models"][name]["parts"]
        for seed in cfg["seeds"]:
            per = {}
            for j, c in enumerate(cats):
                fw = fusion_weight(
                    va.y[:, j],
                    probs[(a, seed, "val")][:, j],
                    probs[(b, seed, "val")][:, j],
                    va.groups,
                    cc["fusion_step"],
                    cc["folds"],
                )
                p = (
                    fw["w_image"] * probs[(a, seed, "val")][:, j]
                    + (1 - fw["w_image"]) * probs[(b, seed, "val")][:, j]
                )
                per[c] = {
                    **fw,
                    "val": {
                        "ece": float(ece(va.y[:, j], p, cc["ece_bins"])),
                        "brier": float(brier(va.y[:, j], p)),
                    },
                }
            doc = {
                "model": name,
                "seed": seed,
                "split": "val",
                "parts": [a, b],
                "manifest_sha256": ds.manifest_sha256,
                "overrides": cfg["overrides"],
                "categories": per,
                "provenance": runtime.provenance(),
            }
            _write(out, name, seed, doc)
            summary[f"{name}_seed{seed}"] = {c: v["w_image"] for c, v in per.items()}
    (out / "calibration" / "DONE").write_text(json.dumps(sorted(summary)) + "\n")
    return summary


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(mconfig.BASE))
    ap.add_argument("overrides", nargs="*", help="key=value (Hydra style)")
    a = ap.parse_args(argv)
    for k, v in run(mconfig.load(a.config, a.overrides)).items():
        print(k, v)


if __name__ == "__main__":
    main()
