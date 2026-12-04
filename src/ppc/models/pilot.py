"""Image-encoder pilot (Phase 2, step 2.3, D-030): which encoder's frozen features carry the
most privacy signal on FineViP?

For every cached encoder: one linear probe per FineViP category (logistic regression,
class-balanced, identical settings for every encoder — no per-encoder tuning), trained on
FineViP **train**, scored on FineViP **val**. Label space for the pilot only: the 11 FineViP
categories with High/Low collapsed and Public excluded (D-037) — independent of the
project's target categories (D-006), so the pilot can run before Phase 1 closes (D-036).
The test split is never read (guard).

  python -m ppc.models.pilot --summary results/p2/features_finevip.json \
      --manifest data/manifests/finevip_fetched.parquet --out results/p2/pilot.json
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from ppc import guard, runtime
from ppc.data import manifest
from ppc.data.finevip import CATEGORIES, PUBLIC
from ppc.evaluation import metrics
from ppc.features import cache

PROBE = {"C": 1.0, "class_weight": "balanced", "max_iter": 2000}  # same for every encoder


def finevip_targets(source_labels: Sequence[Sequence[str]]) -> np.ndarray:
    """Multi-hot over the 11 FineViP categories; X-H and X-L both count as X; Public dropped."""
    idx = {c: j for j, c in enumerate(CATEGORIES)}
    y = np.zeros((len(source_labels), len(CATEGORIES)), dtype=np.int8)
    for i, labels in enumerate(source_labels):
        for lbl in labels:
            if lbl == PUBLIC:
                continue
            cat = lbl.rsplit("-", 1)[0]
            y[i, idx[cat]] = 1
    return y


def probe(x_tr: np.ndarray, y_tr: np.ndarray, x_va: np.ndarray) -> np.ndarray:
    from sklearn.linear_model import LogisticRegression

    scores = np.zeros((x_va.shape[0], y_tr.shape[1]))
    for j in range(y_tr.shape[1]):
        if y_tr[:, j].min() == y_tr[:, j].max():  # no positives (or all) in train
            scores[:, j] = y_tr[0, j]
            continue
        clf = LogisticRegression(**PROBE).fit(x_tr, y_tr[:, j])
        scores[:, j] = clf.predict_proba(x_va)[:, 1]
    return scores


def run(summary_path: str | Path, manifest_path: str | Path, root: Path = cache.ROOT) -> dict:
    for s in ("train", "val"):
        guard.assert_split_allowed(s)
    summary = json.loads(Path(summary_path).read_text())
    df = manifest.read(manifest_path).set_index("item_id")
    out: dict = {
        "provenance": runtime.provenance(),
        "manifest": str(manifest_path),
        "label_space": "FineViP 11 categories, H/L collapsed, Public excluded (D-037)",
        "probe": PROBE,
        "categories": CATEGORIES,
        "encoders": {},
    }
    for name, entry in summary["entries"].items():
        feats, items, meta = cache.load(root, entry["key"], manifest_path)
        if meta["modality"] != "image":
            continue
        y = finevip_targets(df.loc[items["item_id"], "source_labels"].tolist())
        tr, va = (items["split"] == "train").to_numpy(), (items["split"] == "val").to_numpy()
        t0 = time.time()
        scores = probe(feats[tr], y[tr], feats[va])
        res = metrics.summarise(y[va], scores, CATEGORIES)
        out["encoders"][name] = {
            "key": entry["key"],
            "dim": meta["dim"],
            "n_train": int(tr.sum()),
            "n_val": int(va.sum()),
            "missing_items": meta["missing_items"],
            "extract_seconds": meta.get("seconds"),
            "probe_seconds": round(time.time() - t0, 1),
            "val_macro_ap": res["macro_ap"],
            "val_macro_f1": res["macro_f1"],
            "val_micro_f1": res["micro_f1"],
            "val_per_category": res["per_category"],
        }
    ranked = sorted(out["encoders"], key=lambda n: -(out["encoders"][n]["val_macro_ap"] or 0))
    out["ranking_by_val_macro_ap"] = ranked
    out["note"] = (
        "Choose in D-030 from this table (AP, F1, speed, memory); never re-run after test results."
    )
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--summary", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--root", default=str(cache.ROOT))
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = run(a.summary, a.manifest, Path(a.root))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    table = pd.DataFrame(
        {
            n: {k: v for k, v in e.items() if k.startswith("val_macro") or k == "dim"}
            for n, e in res["encoders"].items()
        }
    ).T
    print(table.to_string())


if __name__ == "__main__":
    main()
