"""Feature cache: data/features/<encoder>__<manifest sha12>__p<preprocessing>/ (D-031).

    features.npy   float32 (n, dim), rows aligned with items.parquet
    items.parquet  item_id, split
    meta.json      encoder, manifest path + full sha256, preprocessing version, counts,
                   missing items, provenance

The key changes whenever the encoder, the manifest content or the preprocessing changes,
so stale features can never be reused; `load` re-checks the manifest hash.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from ppc import runtime
from ppc.data import manifest
from ppc.features.encoders import PREPROCESSING_VERSION

ROOT = Path("data/features")


def key(encoder: str, manifest_sha: str, splits: Sequence[str] = ()) -> str:
    """Cache entry name. Test features get their own entry (suffix `__test`): the train/val
    entry exists long before the policy freeze, so without it a later test extraction of the
    same manifest would be skipped as "already cached" and the test run would have no
    features. Train/val keys are unchanged."""
    k = f"{encoder}__{manifest_sha[:12]}__p{PREPROCESSING_VERSION}"
    return k + "__test" if "test" in splits else k


def save(root: Path, k: str, feats: np.ndarray, items: pd.DataFrame, meta: dict) -> Path:
    d = root / k
    d.mkdir(parents=True, exist_ok=True)
    np.save(d / "features.npy", feats.astype(np.float32))
    items[["item_id", "split"]].to_parquet(d / "items.parquet", index=False)
    full = {
        **meta,
        "key": k,
        "n": int(feats.shape[0]),
        "dim": int(feats.shape[1]),
        "preprocessing_version": PREPROCESSING_VERSION,
        "provenance": runtime.provenance(),
    }
    (d / "meta.json").write_text(json.dumps(full, indent=2) + "\n")  # written last = complete
    return d


def exists(root: Path, k: str) -> bool:
    return (root / k / "meta.json").exists()


def load(
    root: Path, k: str, manifest_path: str | Path | None = None
) -> tuple[np.ndarray, pd.DataFrame, dict]:
    d = root / k
    meta = json.loads((d / "meta.json").read_text())
    if manifest_path is not None and manifest.file_sha256(manifest_path) != meta["manifest_sha256"]:
        raise ValueError(f"{k}: manifest changed since extraction — re-extract (new key)")
    feats = np.load(d / "features.npy")
    items = pd.read_parquet(d / "items.parquet")
    if len(items) != feats.shape[0]:
        raise ValueError(f"{k}: features and items are misaligned")
    return feats, items, meta
