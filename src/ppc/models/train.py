"""Train the thesis detector heads M1 (image), M2 (caption) and M4 (early fusion) — D-093.

  python -m ppc.models.train                       # every head model, seeds from the config
  python -m ppc.models.train --models M1 seeds=[0] # one model, Hydra-style overrides

Protocol (identical for every head model, so only the input differs — rule 2):
1. Load train + val of the final manifest with the cached features (`ppc.models.data`); posts
   without BOTH modalities are dropped for all models.
2. Search: every setting of the `search` grid at seed 0, trained on train, scored on val
   macro-AP. All settings are written to `results/p2/search/<M>.json` (nothing hidden).
3. Final: the best setting trained with every seed → `checkpoints/p2/<M>_seed<k>.npz`
   (git-ignored) and `results/p2/train/<M>_seed<k>.json` (config, overrides, provenance,
   feature keys, manifest hash, uncalibrated val metrics, loss curve).
M3 has no head: it fuses calibrated M1/M2 scores in `ppc.models.calibrate`.
The test split is never loaded here.
"""

from __future__ import annotations

import argparse
import itertools
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ppc import runtime
from ppc.evaluation.metrics import average_precision
from ppc.labels.mapping import MappingTable
from ppc.models import config as mconfig
from ppc.models import data as mdata
from ppc.models.heads import Head, HeadConfig, bce, sigmoid


def macro_ap(y: np.ndarray, s: np.ndarray) -> float | None:
    aps = [average_precision(y[:, j], s[:, j]) for j in range(y.shape[1]) if y[:, j].any()]
    aps = [a for a in aps if a is not None]
    return float(np.mean(aps)) if aps else None


def val_metrics(y: np.ndarray, z: np.ndarray, categories: Sequence[str]) -> dict:
    p = sigmoid(z)
    per = {}
    for j, c in enumerate(categories):
        per[c] = {"positives": int(y[:, j].sum()), "ap": average_precision(y[:, j], p[:, j])}
    return {"macro_ap": macro_ap(y, p), "val_loss": bce(y, z), "per_category": per}


def grid(search: dict) -> list[dict]:
    keys = sorted(search)
    return [
        dict(zip(keys, vals, strict=True)) for vals in itertools.product(*(search[k] for k in keys))
    ]


def load_data(cfg: dict) -> mdata.Dataset:
    cats = MappingTable.load(cfg["mapping"]).categories
    return mdata.load(
        cfg["manifest"],
        cfg["features_summary"],
        cfg["encoders"],
        cats,
        splits=("train", "val"),
        root=Path(cfg["features_root"]),
    )


def _mlflow_log(run_name: str, params: dict, metrics: dict) -> None:
    """Log to local MLflow when it is installed (research extra); silent otherwise."""
    try:
        import mlflow  # type: ignore[import-not-found]
    except ImportError:
        return
    mlflow.set_experiment("p2-detectors")
    with mlflow.start_run(run_name=run_name):
        mlflow.log_params({k: str(v) for k, v in params.items()})
        mlflow.log_metrics({k: float(v) for k, v in metrics.items() if v is not None})


def train_model(cfg: dict, ds: mdata.Dataset, name: str) -> dict:
    spec = cfg["models"][name]
    tr, va = ds.subset("train"), ds.subset("val")
    xtr, xva = tr.x(spec["inputs"]), va.x(spec["inputs"])
    out = Path(cfg["out"])
    common = {
        "model": name,
        "inputs": spec["inputs"],
        "encoders": {m: ds.encoders[m] for m in spec["inputs"]},
        "feature_keys": {m: ds.feature_keys[m] for m in spec["inputs"]},
        "manifest": cfg["manifest"],
        "manifest_sha256": ds.manifest_sha256,
        "categories": ds.categories,
        "n_train": len(tr.ids),
        "n_val": len(va.ids),
        "dropped": ds.dropped,
        "overrides": cfg["overrides"],
    }
    # 2. search at seed 0
    rows = []
    for setting in grid(cfg["search"]):
        hc = HeadConfig(**{**cfg["head"], **setting})
        h = Head(hc, xtr.shape[1], len(ds.categories), seed=0).fit(xtr, tr.y, xva, va.y)
        m = val_metrics(va.y, h.logits(xva), ds.categories)
        rows.append({"setting": setting, "best_epoch": h.best_epoch, **m})
    scored = [r for r in rows if r[cfg["selection_metric"]] is not None]
    if not scored:
        raise ValueError(f"{name}: no validation positives — cannot select a setting")
    best = max(scored, key=lambda r: (r[cfg["selection_metric"]], -r["val_loss"]))
    search_doc = {
        **common,
        "provenance": runtime.provenance(),
        "selection_metric": cfg["selection_metric"],
        "selected": best["setting"],
        "settings": rows,
    }
    (out / "search").mkdir(parents=True, exist_ok=True)
    (out / "search" / f"{name}.json").write_text(json.dumps(search_doc, indent=2) + "\n")
    # 3. final seeds
    hc = HeadConfig(**{**cfg["head"], **best["setting"]})
    summary = {}
    for seed in cfg["seeds"]:
        h = Head(hc, xtr.shape[1], len(ds.categories), seed=seed).fit(xtr, tr.y, xva, va.y)
        ckpt = h.save(Path(cfg["checkpoints"]) / f"{name}_seed{seed}.npz")
        m = val_metrics(va.y, h.logits(xva), ds.categories)
        doc = {
            **common,
            "seed": seed,
            "head": asdict(hc),
            "checkpoint": str(ckpt),
            "best_epoch": h.best_epoch,
            "pos_weight": dict(zip(ds.categories, map(float, h.pos_weight), strict=True)),
            "val_uncalibrated": m,
            "history": h.history,
            "provenance": runtime.provenance(),
        }
        (out / "train").mkdir(parents=True, exist_ok=True)
        (out / "train" / f"{name}_seed{seed}.json").write_text(json.dumps(doc, indent=2) + "\n")
        _mlflow_log(
            f"{name}_seed{seed}", {**best["setting"], "seed": seed}, {"val_macro_ap": m["macro_ap"]}
        )
        summary[seed] = m["macro_ap"]
    return {"selected": best["setting"], "val_macro_ap": summary}


def run(cfg: dict, models: Sequence[str] | None = None) -> dict:
    ds = load_data(cfg)
    names = list(models) if models else mconfig.head_models(cfg)
    res = {n: train_model(cfg, ds, n) for n in names}
    done = Path(cfg["out"]) / "train" / "DONE"
    done.parent.mkdir(parents=True, exist_ok=True)
    done.write_text(json.dumps({"models": names, "seeds": cfg["seeds"]}) + "\n")
    return res


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(mconfig.BASE))
    ap.add_argument("--models", nargs="+", help="subset of head models (default: M1 M2 M4)")
    ap.add_argument("overrides", nargs="*", help="key=value (Hydra style)")
    a = ap.parse_args(argv)
    if a.models:  # key=value after a list option belongs to the overrides
        a.overrides += [x for x in a.models if "=" in x]
        a.models = [x for x in a.models if "=" not in x] or None
    cfg = mconfig.load(a.config, a.overrides)
    for name, r in run(cfg, a.models).items():
        print(f"{name}: selected {r['selected']} val macro-AP by seed {r['val_macro_ap']}")


if __name__ == "__main__":
    main()
