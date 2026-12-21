"""Extract encoder features for a manifest into the cache (Phase 2; GPU on Colab/Kaggle).

  python -m ppc.features.extract --manifest data/manifests/finevip_fetched.parquet \
      --encoders clip-vit-b-32 siglip-vit-b-16 --splits train val \
      --summary results/p2/features_finevip.json

Images come from the SHA-256 image cache (FineViP) or from a path relative to
--image-root (PRISM). Captions are encoded for text encoders. Requested splits pass the
test-split guard. Finished cache entries are skipped (resumable).
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from ppc import guard, runtime
from ppc.data import images, manifest
from ppc.features import cache, encoders


def inputs(
    df: pd.DataFrame, modality: str, image_cache: Path, image_root: Path
) -> tuple[pd.DataFrame, list]:
    """Rows that have an input for this modality, and the inputs themselves."""
    rows, xs = [], []
    for r in df.itertuples():
        if modality == "text":
            if isinstance(r.caption, str) and r.caption.strip():
                rows.append(r.Index)
                xs.append(r.caption)
            continue
        p = (
            images.cached_file(image_cache, r.image_sha256)
            if isinstance(r.image_sha256, str)
            else None
        )
        if p is None and isinstance(r.image_url, str) and not r.image_url.startswith("http"):
            cand = image_root / r.image_url
            p = cand if cand.exists() else None
        if p is not None:
            rows.append(r.Index)
            xs.append(p)
    return df.loc[rows], xs


def extract(
    manifest_path: str | Path,
    encoder_names: Sequence[str],
    splits: Sequence[str],
    root: Path = cache.ROOT,
    image_cache: Path = Path("data/images"),
    image_root: Path = Path("."),
    batch_size: int = 64,
) -> dict:
    for s in splits:
        guard.assert_split_allowed(s)
    df = manifest.read(manifest_path)
    df = df[df["split"].isin(list(splits))]
    sha = manifest.file_sha256(manifest_path)
    out: dict = {
        "provenance": runtime.provenance(),
        "manifest": str(manifest_path),
        "manifest_sha256": sha,
        "splits": list(splits),
        "entries": {},
    }
    for name in encoder_names:
        enc = encoders.load(name)
        k = cache.key(name, sha, splits)
        if cache.exists(root, k):
            out["entries"][name] = {"key": k, "skipped": "already cached"}
            continue
        rows, xs = inputs(df, enc.modality, image_cache, image_root)
        t0 = time.time()
        feats = enc.encode(xs, batch_size=batch_size)
        secs = round(time.time() - t0, 1)
        cache.save(
            root,
            k,
            feats,
            rows,
            {
                "encoder": name,
                "modality": enc.modality,
                "spec": enc.spec,
                "manifest": str(manifest_path),
                "manifest_sha256": sha,
                "splits": list(splits),
                "missing_items": int(len(df) - len(rows)),
                "seconds": secs,
            },
        )
        out["entries"][name] = {
            "key": k,
            "n": len(rows),
            "missing": int(len(df) - len(rows)),
            "seconds": secs,
            "gpu": runtime.gpu_info().get("gpu"),
        }
        print(f"{name}: {len(rows)} items in {secs}s → {root / k}", flush=True)
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--encoders", nargs="+")
    ap.add_argument("--encoders-config", help="YAML with image/text encoder names (D-030)")
    ap.add_argument("--splits", nargs="+", default=["train", "val"])
    ap.add_argument("--root", default=str(cache.ROOT))
    ap.add_argument("--image-cache", default="data/images")
    ap.add_argument("--image-root", default=".")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--summary", required=True)
    a = ap.parse_args(argv)
    names = list(a.encoders or [])
    if a.encoders_config:
        import yaml

        cfg = yaml.safe_load(Path(a.encoders_config).read_text()) or {}
        names += [cfg[k] for k in ("image", "text", "joint") if cfg.get(k)]
    if not names:
        ap.error("give --encoders or --encoders-config")
    res = extract(
        a.manifest,
        names,
        a.splits,
        Path(a.root),
        Path(a.image_cache),
        Path(a.image_root),
        a.batch_size,
    )
    Path(a.summary).parent.mkdir(parents=True, exist_ok=True)
    Path(a.summary).write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
