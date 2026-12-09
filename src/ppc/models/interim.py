"""Interim image model M1 on FineViP (D-049): the end-to-end path Colab → Azure, before the
thesis data exists. Image only, FineViP's 11 categories (High/Low collapsed, Public excluded;
same label space as the pilot, D-037), official FineViP train/val split (D-021).
It is NOT a thesis result: the API labels it "interim".

Steps (pipeline stages interim.*; run on Colab CPU, no GPU needed):
  features  embed FineViP train+val images with the exported ONNX encoder and the SAME
            preprocessing the API uses (ppc.serving) → no train/serve skew by construction
  train     one class-balanced logistic head per category on train; Platt calibration on
            val; validation scores → thresholds (ppc.policy.thresholds, val only) →
            policy/rules.interim.yaml (generated); metrics incl. ECE before/after
  bundle    encoder + head + model card + SHA256SUMS → artifacts/<name>/
  verify    load the bundle with the API's own code (ImageDetector) and reproduce the
            training scores on validation images

The test split is never read (guard).
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ppc import guard, runtime
from ppc.data import images, manifest
from ppc.data.finevip import CATEGORIES
from ppc.evaluation import metrics
from ppc.models.pilot import finevip_targets
from ppc.policy import generate, thresholds
from ppc.serving import bundle
from ppc.serving.detector import Encoder, ImageDetector

NAME = "interim-m1-clip-b32-v0.1"
OUT = Path("results/interim")
SPLITS = ("train", "val")


# ---------------------------------------------------------------- features
def features(
    manifest_path: Path,
    encoder_dir: Path,
    image_cache: Path,
    out: Path,
    batch: int = 32,
    limit: int | None = None,
) -> dict:
    for s in SPLITS:
        guard.assert_split_allowed(s)
    df = manifest.read(manifest_path)
    df = df[df["split"].isin(SPLITS) & df["image_sha256"].notna()].reset_index(drop=True)
    if limit:
        df = df.groupby("split", group_keys=False).head(limit).reset_index(drop=True)
    enc = Encoder(
        encoder_dir / "encoder.onnx", json.loads((encoder_dir / "encoder.json").read_text())
    )
    keep, embs, t0 = [], [], time.time()
    for i in range(0, len(df), batch):
        part = df.iloc[i : i + batch]
        data, idx = [], []
        for j, sha in zip(part.index, part["image_sha256"], strict=True):
            p = images.cached_file(image_cache, sha)
            if p is not None:
                data.append(p.read_bytes())
                idx.append(j)
        if data:
            try:
                embs.append(enc.embed(data, batch=batch))
                keep += idx
            except Exception:  # an undecodable image: embed one by one, skip the bad ones
                for j, d in zip(idx, data, strict=True):
                    try:
                        embs.append(enc.embed([d]))
                        keep.append(j)
                    except Exception:
                        pass
        if (i // batch) % 50 == 0:
            print(f"embedded {i + len(part)}/{len(df)} in {time.time() - t0:.0f}s", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    E = np.concatenate(embs).astype(np.float32)
    np.save(out / "embeddings.npy", E)
    df.loc[keep, ["item_id", "split"]].to_parquet(out / "items.parquet", index=False)
    rep = {
        "provenance": runtime.provenance(),
        "manifest_sha256": manifest.file_sha256(manifest_path),
        "encoder_sha256": bundle.sha256(encoder_dir / "encoder.onnx"),
        "items": len(keep),
        "skipped": int(len(df) - len(keep)),
        "dim": int(E.shape[1]),
        "seconds": round(time.time() - t0, 1),
    }
    (out / "features.json").write_text(json.dumps(rep, indent=2) + "\n")
    return rep


# ---------------------------------------------------------------- train
def _platt(z: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Fit p = sigmoid(a*z + b) on validation logits (calibration only, val split)."""
    from sklearn.linear_model import LogisticRegression

    if y.min() == y.max():
        return 1.0, 0.0
    m = LogisticRegression(C=1e6, max_iter=1000).fit(z.reshape(-1, 1), y)
    return float(m.coef_[0, 0]), float(m.intercept_[0])


def train(
    feat_dir: Path, manifest_path: Path, policy_config: Path, out: Path, policy_out: Path
) -> dict:
    from sklearn.linear_model import LogisticRegression

    E = np.load(feat_dir / "embeddings.npy")
    items = pd.read_parquet(feat_dir / "items.parquet")
    for s in set(items["split"]):
        guard.assert_split_allowed(s)
    df = manifest.read(manifest_path).set_index("item_id")
    Y = finevip_targets(df.loc[items["item_id"], "source_labels"].tolist())
    tr, va = (items["split"] == "train").to_numpy(), (items["split"] == "val").to_numpy()
    K, D = Y.shape[1], E.shape[1]
    # Untrained category (no train positives): a head that always scores ~0, on BOTH the
    # training and the serving side — never an implicit 0.5 (caught by the parity check).
    W, b = np.zeros((K, D), np.float32), np.full(K, -20.0, np.float32)
    cal_a, cal_b = np.ones(K, np.float32), np.zeros(K, np.float32)
    trained = np.zeros(K, bool)
    for k in range(K):
        y_tr = Y[tr, k]
        if y_tr.min() == y_tr.max():
            continue
        clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000).fit(E[tr], y_tr)
        W[k], b[k] = clf.coef_[0], clf.intercept_[0]
        trained[k] = True
        cal_a[k], cal_b[k] = _platt(E[va] @ W[k] + b[k], Y[va, k])
    # One formula for every category, identical to ImageDetector.scores_from_embeddings.
    Z = E[va] @ W.T + b
    raw_val = 1 / (1 + np.exp(-Z))
    cal_val = 1 / (1 + np.exp(-(cal_a * Z + cal_b)))
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "head.npz", W=W, b=b, cal_a=cal_a, cal_b=cal_b)
    vs = pd.DataFrame({"item_id": items.loc[va, "item_id"].to_numpy(), "split": "val"})
    for k, c in enumerate(CATEGORIES):
        vs[f"y_{c}"], vs[f"p_{c}"] = Y[va, k], cal_val[:, k]
    vs.to_parquet(out / "val_scores.parquet", index=False)
    cfg = yaml.safe_load(policy_config.read_text())
    tiers = {c: cfg["categories"][c]["tier"] for c in CATEGORIES}
    th = thresholds.run(vs, tiers)
    (out / "thresholds.json").write_text(json.dumps(th, indent=2) + "\n")
    pol = generate.build(th, cfg, version="interim-0.1", status="interim")
    generate.write(
        pol,
        policy_out,
        "# GENERATED by `python -m ppc.models.interim train` — do not edit by hand.\n"
        "# Interim policy for the FineViP image model (D-049, D-051): provisional tiers,\n"
        "# thresholds chosen on FineViP validation. Not policy-v1.0, not a thesis result.\n",
    )
    summ = metrics.summarise(Y[va], cal_val, CATEGORIES)
    per = {
        c: {
            "val_ap": summ["per_category"][c]["ap"],
            "ece_before": metrics.ece(Y[va, k], raw_val[:, k]),
            "ece_after": metrics.ece(Y[va, k], cal_val[:, k]),
            "threshold": th["categories"][c]["chosen"]["threshold"],
            "recall_at_threshold": th["categories"][c]["chosen"]["recall"],
            "val_positives": int(Y[va, k].sum()),
        }
        for k, c in enumerate(CATEGORIES)
    }
    rep = {
        "provenance": runtime.provenance(),
        "name": NAME,
        "n_train": int(tr.sum()),
        "n_val": int(va.sum()),
        "val_macro_ap": summ["macro_ap"],
        "calibration": "Platt (temperature + bias) on validation",
        "per_category": per,
        "policy_file": str(policy_out),
        "policy_version": pol["version"],
    }
    (out / "metrics.json").write_text(json.dumps(rep, indent=2) + "\n")
    return rep


# ---------------------------------------------------------------- bundle + verify
def make_bundle(encoder_dir: Path, train_dir: Path, out_dir: Path, name: str = NAME) -> Path:
    target = out_dir / name
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy(encoder_dir / "encoder.onnx", target / "encoder.onnx")
    shutil.copy(encoder_dir / "encoder.json", target / "encoder.json")
    shutil.copy(train_dir / "head.npz", target / "head.npz")
    m = json.loads((train_dir / "metrics.json").read_text())
    card = {
        "name": name,
        "kind": "interim",
        "variants": ["M1"],
        "categories": CATEGORIES,
        "label_space": "FineViP 11 categories, High/Low collapsed, Public excluded (D-037)",
        "data": "FineViP official train (fit) / val (calibration, thresholds) — D-021",
        "head": "class-balanced logistic regression per category on L2-normalised embeddings",
        "calibration": m["calibration"],
        "val_macro_ap": m["val_macro_ap"],
        "per_category": m["per_category"],
        "policy_version": m["policy_version"],
        "training_provenance": m["provenance"],
        "not_for": "thesis results (interim, image only, provisional tiers — D-049)",
    }
    (target / "model.json").write_text(json.dumps(card, indent=2) + "\n")
    bundle.write_sums(target)
    return target


def verify(
    bundle_dir: Path,
    train_dir: Path,
    feat_dir: Path,
    manifest_path: Path,
    image_cache: Path,
    n: int = 64,
) -> dict:
    """Serve-path parity: the API's ImageDetector must reproduce the training scores."""
    det = ImageDetector(bundle_dir)
    vs = pd.read_parquet(train_dir / "val_scores.parquet").head(n)
    df = manifest.read(manifest_path).set_index("item_id")
    diffs = []
    for item, row in vs.set_index("item_id").iterrows():
        p = images.cached_file(image_cache, df.loc[item, "image_sha256"])
        served = det.predict(p.read_bytes())
        diffs += [abs(served[c] - row[f"p_{c}"]) for c in det.categories]
    worst = float(max(diffs)) if diffs else None
    rep = {
        "bundle": bundle_dir.name,
        "items": len(vs),
        "max_abs_score_diff": worst,
        "ok": worst is not None and worst < 1e-3,
    }
    (train_dir / "verify.json").write_text(json.dumps(rep, indent=2) + "\n")
    if not rep["ok"]:
        raise SystemExit(f"serve-path parity failed: max |served - trained| = {worst}")
    return rep


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("features")
    f.add_argument("--manifest", default="data/manifests/finevip_fetched.parquet")
    f.add_argument("--encoder", default="data/features/encoder-clip-vit-b-32")
    f.add_argument("--images", default="data/images")
    f.add_argument("--out", default="data/features/interim")
    f.add_argument("--limit", type=int, help="items per split (smoke runs only)")
    t = sub.add_parser("train")
    t.add_argument("--features", default="data/features/interim")
    t.add_argument("--manifest", default="data/manifests/finevip_fetched.parquet")
    t.add_argument("--policy-config", default="configs/interim/finevip_policy.yaml")
    t.add_argument("--out", default=str(OUT))
    t.add_argument("--policy-out", default="policy/rules.interim.yaml")
    b = sub.add_parser("bundle")
    b.add_argument("--encoder", default="data/features/encoder-clip-vit-b-32")
    b.add_argument("--train", default=str(OUT))
    b.add_argument("--out", default="checkpoints/bundles")
    v = sub.add_parser("verify")
    v.add_argument("--bundle", default=f"checkpoints/bundles/{NAME}")
    v.add_argument("--train", default=str(OUT))
    v.add_argument("--features", default="data/features/interim")
    v.add_argument("--manifest", default="data/manifests/finevip_fetched.parquet")
    v.add_argument("--images", default="data/images")
    a = ap.parse_args(argv)
    if a.cmd == "features":
        res = features(
            Path(a.manifest), Path(a.encoder), Path(a.images), Path(a.out), limit=a.limit
        )
    elif a.cmd == "train":
        res = train(
            Path(a.features),
            Path(a.manifest),
            Path(a.policy_config),
            Path(a.out),
            Path(a.policy_out),
        )
    elif a.cmd == "bundle":
        res = {"bundle": str(make_bundle(Path(a.encoder), Path(a.train), Path(a.out)))}
    else:
        res = verify(
            Path(a.bundle), Path(a.train), Path(a.features), Path(a.manifest), Path(a.images)
        )
    print(json.dumps(res, indent=2)[:3000])


if __name__ == "__main__":
    main()
