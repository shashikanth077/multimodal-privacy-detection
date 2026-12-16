"""Interim image model M1 on FineViP (D-049): the end-to-end path Colab → Azure, before the
thesis data exists. Image only, FineViP's 11 categories (High/Low collapsed, Public excluded;
same label space as the pilot, D-037), official FineViP train/val split (D-021).
It is NOT a thesis result: the API labels it "interim".

A run config (configs/interim/v0.N.yaml) names the model and sets the harmless-image options
of D-084: extra negatives from harmless-image manifests (ppc.data.benign), share-weighted
calibration and thresholds, and a cap on warnings for harmless validation images.
`audit` reports how often a trained model's policy warns on harmless validation images.

Steps (pipeline stages interim.*; run on Colab CPU, no GPU needed):
  features  embed FineViP train+val images with the exported ONNX encoder and the SAME
            preprocessing the API uses (ppc.serving) → no train/serve skew by construction
  train     one class-balanced logistic head per category on train; Platt calibration on
            val; validation scores → thresholds (ppc.policy.thresholds, val only) →
            policy/rules.interim.yaml (generated); metrics incl. ECE before/after
  bundle    encoder + head + model card + SHA256SUMS → artifacts/<name>/
  verify    load the bundle with the API's own code (ImageDetector) and reproduce the
            training scores on validation images
  audit     harmless-image report for an existing run + policy (e.g. the served v0.1)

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
from ppc.policy.engine import CategoryScore, decide
from ppc.policy.schema import Policy
from ppc.serving import bundle
from ppc.serving.detector import Encoder, ImageDetector

NAME = "interim-m1-clip-b32-v0.1"
OUT = Path("results/interim")
SPLITS = ("train", "val")
CONFIG = Path("configs/interim/v0.2.yaml")
PUBLIC = "Public"
DEFAULTS: dict = {
    "name": NAME,
    "policy_version": "interim-0.1",
    "extra_negatives": [],
    "harmless": {"target_share": None, "max_benign_rate": None, "min_items": None},
}


def load_config(path: Path | None) -> dict:
    """Run config with defaults; no path → the v0.1 behaviour."""
    cfg = {**DEFAULTS, "harmless": dict(DEFAULTS["harmless"])}
    if path is not None:
        raw = yaml.safe_load(Path(path).read_text()) or {}
        cfg.update({k: v for k, v in raw.items() if k != "harmless"})
        cfg["harmless"].update(raw.get("harmless") or {})
    cfg["extra_negatives"] = [Path(p) for p in cfg["extra_negatives"]]
    return cfg


def _manifests(paths: Path | Sequence[Path]) -> list[Path]:
    return [Path(paths)] if isinstance(paths, str | Path) else [Path(p) for p in paths]


def read_manifests(paths: Path | Sequence[Path]) -> pd.DataFrame:
    """FineViP manifest first, then harmless-image manifests; extra rows must be Public only."""
    frames = []
    for i, p in enumerate(_manifests(paths)):
        if not p.exists():
            raise FileNotFoundError(
                f"{p} not found. Build harmless-image manifests with `python -m ppc.data.benign "
                "build` and `python -m ppc.data.images fetch` (see configs/interim/v0.2.yaml)."
            )
        df = manifest.read(p)
        if i > 0 and not df["source_labels"].map(lambda v: list(v) == [PUBLIC]).all():
            raise ValueError(f"{p}: extra negatives must be labelled exactly ['{PUBLIC}']")
        frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    if out["item_id"].duplicated().any():
        raise ValueError("item_id collides across manifests")
    return out


def primary_dataset(paths: Path | Sequence[Path]) -> str:
    """The dataset of the first manifest (FineViP): metrics are reported on it alone."""
    return str(manifest.read(_manifests(paths)[0])["dataset"].iloc[0])


def is_benign(source_labels: Sequence[Sequence[str]]) -> np.ndarray:
    """A harmless image: labelled Public (FineViP's Public never co-occurs with a category)."""
    return np.array([PUBLIC in list(v) for v in source_labels], dtype=bool)


# ---------------------------------------------------------------- features
def features(
    manifest_path: Path | Sequence[Path],
    encoder_dir: Path,
    image_cache: Path,
    out: Path,
    batch: int = 32,
    limit: int | None = None,
    reuse: Path | None = None,
) -> dict:
    """Embed train+val images of the FineViP manifest and of any harmless-image manifests.

    `reuse` points at an earlier features folder made with the same encoder: rows found there
    (by item_id) are copied instead of embedded again, so v0.2 embeds only the new images.

    An extra image whose bytes equal a FineViP image (same SHA-256) is dropped, so the same
    picture can never be a FineViP positive and an extra negative, or cross splits.
    """
    for s in SPLITS:
        guard.assert_split_allowed(s)
    paths = _manifests(manifest_path)
    df = read_manifests(paths)
    df = df[df["split"].isin(SPLITS) & df["image_sha256"].notna()].reset_index(drop=True)
    first = (df["dataset"] == primary_dataset(paths)).to_numpy()
    dup = ~first & (
        df["image_sha256"].isin(df.loc[first, "image_sha256"])
        | df["image_sha256"].duplicated(keep="first")
    )
    dropped_duplicates = int(dup.sum())
    df = df[~dup].reset_index(drop=True)
    if limit:
        df = df.groupby(["dataset", "split"], group_keys=False).head(limit).reset_index(drop=True)
    enc = Encoder(
        encoder_dir / "encoder.onnx", json.loads((encoder_dir / "encoder.json").read_text())
    )
    old: dict[str, np.ndarray] = {}
    if reuse is not None:
        prev = json.loads((reuse / "features.json").read_text())
        if prev["encoder_sha256"] != bundle.sha256(encoder_dir / "encoder.onnx"):
            raise ValueError(f"{reuse} was embedded with a different encoder; cannot reuse")
        ids = pd.read_parquet(reuse / "items.parquet")["item_id"].tolist()
        old = dict(zip(ids, np.load(reuse / "embeddings.npy"), strict=True))
    keep, embs, t0 = [], [], time.time()
    reused = df.index[df["item_id"].isin(old)].tolist()
    if reused:
        embs.append(np.stack([old[i] for i in df.loc[reused, "item_id"]]))
        keep += reused
    todo = df.drop(index=reused)
    for i in range(0, len(todo), batch):
        part = todo.iloc[i : i + batch]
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
            print(f"embedded {i + len(part)}/{len(todo)} in {time.time() - t0:.0f}s", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    order = np.argsort(np.asarray(keep), kind="stable")  # back to manifest order
    E = np.concatenate(embs).astype(np.float32)[order]
    keep = sorted(keep)
    np.save(out / "embeddings.npy", E)
    kept = df.loc[keep, ["item_id", "split", "dataset"]]
    kept.to_parquet(out / "items.parquet", index=False)
    rep = {
        "provenance": runtime.provenance(),
        "manifest_sha256": manifest.file_sha256(paths[0]),
        "extra_manifests_sha256": {str(p): manifest.file_sha256(p) for p in paths[1:]},
        "encoder_sha256": bundle.sha256(encoder_dir / "encoder.onnx"),
        "items": len(keep),
        "per_dataset_split": {
            f"{d}/{sp}": int(n) for (d, sp), n in kept.groupby(["dataset", "split"]).size().items()
        },
        "skipped": int(len(df) - len(keep)),
        "reused_from": None if reuse is None else str(reuse),
        "reused_items": len(reused),
        "dropped_duplicate_extra_images": dropped_duplicates,
        "dim": int(E.shape[1]),
        "seconds": round(time.time() - t0, 1),
    }
    (out / "features.json").write_text(json.dumps(rep, indent=2) + "\n")
    return rep


# ---------------------------------------------------------------- train
def _platt(z: np.ndarray, y: np.ndarray, w: np.ndarray | None = None) -> tuple[float, float]:
    """Fit p = sigmoid(a*z + b) on validation logits (calibration only, val split).

    `w` reweights rows (D-084 share weighting): the calibrated score then means "share of
    posts like this one with the label" under the stated harmless share, not under
    FineViP's mostly-private mix."""
    from sklearn.linear_model import LogisticRegression

    if y.min() == y.max():
        return 1.0, 0.0
    m = LogisticRegression(C=1e6, max_iter=1000).fit(z.reshape(-1, 1), y, sample_weight=w)
    return float(m.coef_[0, 0]), float(m.intercept_[0])


def train(
    feat_dir: Path,
    manifest_path: Path | Sequence[Path],
    policy_config: Path,
    out: Path,
    policy_out: Path,
    run: dict | None = None,
) -> dict:
    from sklearn.linear_model import LogisticRegression

    run = run or load_config(None)
    harmless = run["harmless"]
    E = np.load(feat_dir / "embeddings.npy")
    items = pd.read_parquet(feat_dir / "items.parquet")
    for s in set(items["split"]):
        guard.assert_split_allowed(s)
    df = read_manifests(manifest_path).set_index("item_id")
    missing = set(items["item_id"]) - set(df.index)
    if missing:
        raise ValueError(f"{len(missing)} feature rows are not in the manifests given")
    src = df.loc[items["item_id"], "source_labels"].tolist()
    Y, benign = finevip_targets(src), is_benign(src)
    dataset = df.loc[items["item_id"], "dataset"].to_numpy()
    main_ds = primary_dataset(manifest_path)
    tr, va = (items["split"] == "train").to_numpy(), (items["split"] == "val").to_numpy()
    w_val = (
        thresholds.share_weights(benign[va], harmless["target_share"])
        if harmless["target_share"] is not None
        else None
    )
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
        cal_a[k], cal_b[k] = _platt(E[va] @ W[k] + b[k], Y[va, k], w_val)
    # One formula for every category, identical to ImageDetector.scores_from_embeddings.
    Z = E[va] @ W.T + b
    raw_val = 1 / (1 + np.exp(-Z))
    cal_val = 1 / (1 + np.exp(-(cal_a * Z + cal_b)))
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "head.npz", W=W, b=b, cal_a=cal_a, cal_b=cal_b)
    vs = pd.DataFrame(
        {
            "item_id": items.loc[va, "item_id"].to_numpy(),
            "split": "val",
            "dataset": dataset[va],
            "benign": benign[va],
        }
    )
    for k, c in enumerate(CATEGORIES):
        vs[f"y_{c}"], vs[f"p_{c}"] = Y[va, k], cal_val[:, k]
    vs.to_parquet(out / "val_scores.parquet", index=False)
    cfg = yaml.safe_load(policy_config.read_text())
    tiers = {c: cfg["categories"][c]["tier"] for c in CATEGORIES}
    use_benign = harmless["target_share"] is not None or harmless["max_benign_rate"] is not None
    th = thresholds.run(
        vs,
        tiers,
        benign_col="benign" if use_benign else None,
        target_benign_share=harmless["target_share"],
        max_benign_rate=harmless["max_benign_rate"],
        min_benign=harmless["min_items"],
    )
    (out / "thresholds.json").write_text(json.dumps(th, indent=2) + "\n")
    pol = generate.build(th, cfg, version=run["policy_version"], status="interim")
    generate.write(
        pol,
        policy_out,
        "# GENERATED by `python -m ppc.models.interim train` — do not edit by hand.\n"
        "# Interim policy for the FineViP image model (D-049, D-051): provisional tiers,\n"
        "# thresholds chosen on FineViP validation. Not policy-v1.0, not a thesis result.\n",
    )
    harm = harmless_report(vs, Policy.model_validate(pol))
    (out / "harmless.json").write_text(json.dumps(harm, indent=2) + "\n")
    # AP / ECE on FineViP validation only, so runs with and without extra negatives compare.
    fv = va & (dataset == main_ds)
    fvv = fv[va]
    summ = metrics.summarise(Y[fv], cal_val[fvv], CATEGORIES)
    per = {
        c: {
            "val_ap": summ["per_category"][c]["ap"],
            "ece_before": metrics.ece(Y[fv, k], raw_val[fvv, k]),
            "ece_after": metrics.ece(Y[fv, k], cal_val[fvv, k]),
            "threshold": th["categories"][c]["chosen"]["threshold"],
            "recall_at_threshold": th["categories"][c]["chosen"]["recall"],
            "harmless_warning_rate": harm["per_category_fire_rate"].get(c),
            "val_positives": int(Y[fv, k].sum()),
        }
        for k, c in enumerate(CATEGORIES)
    }
    rep = {
        "provenance": runtime.provenance(),
        "name": run["name"],
        "n_train": int(tr.sum()),
        "n_val": int(va.sum()),
        "n_train_extra_negatives": int((tr & (dataset != main_ds)).sum()),
        "n_val_finevip": int(fv.sum()),
        "val_macro_ap": summ["macro_ap"],
        "calibration": "Platt (temperature + bias) on validation"
        + (
            f", harmless rows weighted to a {harmless['target_share']} share (D-084)"
            if harmless["target_share"] is not None
            else ""
        ),
        "harmless_options": harmless,
        "harmless_summary": {
            "benign_val_items": harm["benign_items"],
            "any_warning_rate": harm["any_warning_rate"],
            "private_val_warned_rate": harm["private_warned_rate"],
        },
        "per_category": per,
        "policy_file": str(policy_out),
        "policy_version": pol["version"],
    }
    (out / "metrics.json").write_text(json.dumps(rep, indent=2) + "\n")
    return rep


# ---------------------------------------------------------------- harmless-image report
def harmless_report(vs: pd.DataFrame, policy: Policy) -> dict:
    """How the policy treats harmless validation images (and, for contrast, private ones).

    Every row goes through the real policy engine, so the numbers are what a user would see.
    `vs` needs `benign`, `dataset` and `p_<category>` columns (validation rows only).
    """
    if set(vs["split"]) != {"val"}:
        raise ValueError("the harmless-image report reads validation rows only")
    cats = list(policy.categories)
    actions, fired = [], {c: [] for c in cats}
    for _, row in vs.iterrows():
        d = decide(
            policy,
            [CategoryScore(category=c, score=float(row[f"p_{c}"]), evidence="image") for c in cats],
        )
        actions.append(d.action)
        for f in d.findings:
            fired[f.category].append(f.action != "no_warning")
    act = pd.Series(actions, index=vs.index)
    ben = vs["benign"].to_numpy().astype(bool)

    def rates(mask: np.ndarray) -> dict:
        n = int(mask.sum())
        a = act[mask]
        return {
            "items": n,
            "no_warning": round(float((a == "no_warning").mean()), 4) if n else None,
            "specific_warning": round(float((a == "specific_warning").mean()), 4) if n else None,
            "request_review": round(float((a == "request_review").mean()), 4) if n else None,
        }

    any_rate = float((act[ben] != "no_warning").mean()) if ben.any() else None
    return {
        "policy_version": policy.version,
        "benign_items": int(ben.sum()),
        "any_warning_rate": None if any_rate is None else round(any_rate, 4),
        "per_dataset": {
            str(d): rates(ben & (vs["dataset"] == d).to_numpy())
            for d in sorted(vs.loc[ben, "dataset"].unique())
        },
        "per_category_fire_rate": {
            c: round(float(np.asarray(fired[c])[ben].mean()), 4) if ben.any() else None
            for c in cats
        },
        "private_warned_rate": (
            round(float((act[~ben] != "no_warning").mean()), 4) if (~ben).any() else None
        ),
        "note": "validation rows only; harmless = labelled Public (FineViP or ppc.data.benign)",
    }


def score_val(
    train_dir: Path, feat_dir: Path, manifest_path: Path | Sequence[Path]
) -> pd.DataFrame:
    """Validation scores of an existing run's head (head.npz) on another features folder.

    Same formula as `train` and ImageDetector, so an older model can be measured on a newer,
    larger validation set (e.g. v0.1 on v0.2's harmless images) without retraining it."""
    h = np.load(train_dir / "head.npz")
    E = np.load(feat_dir / "embeddings.npy")
    items = pd.read_parquet(feat_dir / "items.parquet")
    va = (items["split"] == "val").to_numpy()
    guard.assert_split_allowed("val")
    df = read_manifests(manifest_path).set_index("item_id")
    ids = items.loc[va, "item_id"].to_numpy()
    src = df.loc[ids, "source_labels"].tolist()
    Z = E[va] @ h["W"].T + h["b"]
    P = 1 / (1 + np.exp(-(h["cal_a"] * Z + h["cal_b"])))
    Y = finevip_targets(src)
    vs = pd.DataFrame({"item_id": ids, "split": "val"})
    for k, c in enumerate(CATEGORIES):
        vs[f"y_{c}"], vs[f"p_{c}"] = Y[:, k], P[:, k]
    return vs


def audit(
    train_dir: Path,
    manifest_path: Path | Sequence[Path],
    policy_path: Path,
    out: Path,
    feat_dir: Path | None = None,
) -> dict:
    """Harmless-image report for an existing run and a policy file.

    Scores come from the run's val_scores.parquet, or, with `feat_dir`, from applying the
    run's head to that features folder's validation rows (like-for-like comparisons)."""
    if feat_dir is None:
        vs = pd.read_parquet(train_dir / "val_scores.parquet")
    else:
        vs = score_val(train_dir, feat_dir, manifest_path)
    for s in set(vs["split"]):
        guard.assert_split_allowed(s)
    df = read_manifests(manifest_path).set_index("item_id")
    vs["benign"] = is_benign(df.loc[vs["item_id"], "source_labels"].tolist())
    vs["dataset"] = df.loc[vs["item_id"], "dataset"].to_numpy()
    rep = {
        "provenance": runtime.provenance(),
        "run": str(train_dir),
        "scored_on": "val_scores.parquet" if feat_dir is None else str(feat_dir),
        **harmless_report(vs, Policy.load(policy_path)),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2) + "\n")
    return rep


# ---------------------------------------------------------------- bundle + verify
def make_bundle(encoder_dir: Path, train_dir: Path, out_dir: Path, name: str | None = None) -> Path:
    m = json.loads((train_dir / "metrics.json").read_text())
    name = name or m.get("name", NAME)
    target = out_dir / name
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy(encoder_dir / "encoder.onnx", target / "encoder.onnx")
    shutil.copy(encoder_dir / "encoder.json", target / "encoder.json")
    shutil.copy(train_dir / "head.npz", target / "head.npz")
    extra = m.get("n_train_extra_negatives", 0)
    card = {
        "name": name,
        "kind": "interim",
        "variants": ["M1"],
        "categories": CATEGORIES,
        "label_space": "FineViP 11 categories, High/Low collapsed, Public excluded (D-037)",
        "data": "FineViP official train (fit) / val (calibration, thresholds) — D-021"
        + (
            f"; plus {extra} harmless training images from external public/private datasets "
            "as negatives (D-084)"
            if extra
            else ""
        ),
        "head": "class-balanced logistic regression per category on L2-normalised embeddings",
        "calibration": m["calibration"],
        "val_macro_ap": m["val_macro_ap"],
        "per_category": m["per_category"],
        "harmless_summary": m.get("harmless_summary"),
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
    manifest_path: Path | Sequence[Path],
    image_cache: Path,
    n: int = 64,
) -> dict:
    """Serve-path parity: the API's ImageDetector must reproduce the training scores."""
    det = ImageDetector(bundle_dir)
    vs = pd.read_parquet(train_dir / "val_scores.parquet").head(n)
    df = read_manifests(manifest_path).set_index("item_id")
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
    fin = "data/manifests/finevip_fetched.parquet"
    f = sub.add_parser("features")
    f.add_argument("--manifest", default=fin)
    f.add_argument("--encoder", default="data/features/encoder-clip-vit-b-32")
    f.add_argument("--images", default="data/images")
    f.add_argument("--out", default="data/features/interim")
    f.add_argument("--limit", type=int, help="items per dataset and split (smoke runs only)")
    f.add_argument("--reuse", help="earlier features folder (same encoder) to copy rows from")
    t = sub.add_parser("train")
    t.add_argument("--features", default="data/features/interim")
    t.add_argument("--manifest", default=fin)
    t.add_argument("--policy-config", default="configs/interim/finevip_policy.yaml")
    t.add_argument("--out", default=str(OUT))
    t.add_argument("--policy-out", default="policy/rules.interim.yaml")
    b = sub.add_parser("bundle")
    b.add_argument("--encoder", default="data/features/encoder-clip-vit-b-32")
    b.add_argument("--train", default=str(OUT))
    b.add_argument("--out", default="checkpoints/bundles")
    v = sub.add_parser("verify")
    v.add_argument("--bundle", help="default: checkpoints/bundles/<config name>")
    v.add_argument("--train", default=str(OUT))
    v.add_argument("--features", default="data/features/interim")
    v.add_argument("--manifest", default=fin)
    v.add_argument("--images", default="data/images")
    u = sub.add_parser("audit")
    u.add_argument("--train", default=str(OUT))
    u.add_argument("--manifest", default=fin)
    u.add_argument("--policy", default="policy/rules.interim.yaml")
    u.add_argument("--out", default=str(OUT / "harmless_audit.json"))
    u.add_argument("--features", help="score this features folder's val rows with the run's head")
    for sp in (f, t, b, v, u):
        sp.add_argument("--config", default=str(CONFIG), help="run config (configs/interim/)")
    a = ap.parse_args(argv)
    run = load_config(Path(a.config))
    manifests = [Path(a.manifest), *run["extra_negatives"]] if a.cmd != "bundle" else []
    if a.cmd == "features":
        res = features(
            manifests,
            Path(a.encoder),
            Path(a.images),
            Path(a.out),
            limit=a.limit,
            reuse=Path(a.reuse) if a.reuse else None,
        )
    elif a.cmd == "train":
        res = train(
            Path(a.features),
            manifests,
            Path(a.policy_config),
            Path(a.out),
            Path(a.policy_out),
            run,
        )
    elif a.cmd == "bundle":
        res = {"bundle": str(make_bundle(Path(a.encoder), Path(a.train), Path(a.out)))}
    elif a.cmd == "audit":
        res = audit(
            Path(a.train),
            manifests,
            Path(a.policy),
            Path(a.out),
            feat_dir=Path(a.features) if a.features else None,
        )
    else:
        bundle_dir = Path(a.bundle or f"checkpoints/bundles/{run['name']}")
        res = verify(bundle_dir, Path(a.train), Path(a.features), manifests, Path(a.images))
    print(json.dumps(res, indent=2)[:3000])


if __name__ == "__main__":
    main()
