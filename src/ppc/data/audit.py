"""Dataset audit (Phase 1, week 4) → results/p1/audit.json. The thesis audit table is
generated from this file, never typed by hand (CLAUDE.md rule 5).

Per manifest: items, groups, unit, items per group, captions (presence, length in words,
exact duplicates), images (URL / local hash present, exact duplicate images, duplicates
that cross splits), near-duplicate images by perceptual hash when the images are in the
local cache (`--image-cache`, D-094d), licence and permitted use from
configs/data/licences.yaml (entries still `to_check` are listed), and source-label
frequencies by unit. For split manifests, label
counts are given for train and val only; test gets item counts only, so test labels stay
unseen until policy-v1.0.

Run: uv run python -m ppc.data.audit data/manifests/finevip_raw.parquet \
         data/manifests/prism_raw.parquet --out results/p1/audit.json
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import yaml

from ppc import runtime
from ppc.data import manifest, neardup

OPEN_SPLITS = ("train", "val")
LICENCES = Path("configs/data/licences.yaml")


def _stats(s: pd.Series) -> dict:
    if s.empty:
        return {}
    return {
        "min": int(s.min()),
        "median": float(s.median()),
        "mean": round(float(s.mean()), 2),
        "p95": float(s.quantile(0.95)),
        "max": int(s.max()),
    }


def _label_counts(df: pd.DataFrame) -> dict:
    return dict(sorted(Counter(lbl for labels in df["source_labels"] for lbl in labels).items()))


def audit_one(df: pd.DataFrame) -> dict:
    per_group = df.groupby("group_id").size()
    out: dict = {
        "items": len(df),
        "groups": int(df["group_id"].nunique()),
        "units": dict(Counter(df["unit"])),
        "synthetic_share": round(float(df["synthetic"].mean()), 4),
        "items_per_group": _stats(per_group),
    }
    caps = df["caption"].dropna().astype(str)
    if len(caps):
        words = caps.str.split().str.len()
        out["captions"] = {
            "present": len(caps),
            "words": _stats(words),
            "exact_duplicate_captions": int(caps.duplicated(keep=False).sum()),
        }
    sha = df["image_sha256"].dropna()
    dups = df[df["image_sha256"].notna() & df["image_sha256"].duplicated(keep=False)]
    out["images"] = {
        "with_url_or_path": int(df["image_url"].notna().sum()),
        "with_sha256": len(sha),
        "exact_duplicate_items": len(dups),
        "exact_duplicate_groups": int(dups["image_sha256"].nunique()),
    }
    if df["split"].notna().any():
        cross = dups.groupby("image_sha256")["split"].nunique()
        out["images"]["duplicates_across_splits"] = int((cross > 1).sum())
        out["splits"] = {
            str(s): {"items": len(p), "groups": int(p["group_id"].nunique())}
            for s, p in df.groupby("split")
        }
        out["source_label_counts"] = {
            s: _label_counts(df[df["split"] == s]) for s in OPEN_SPLITS if (df["split"] == s).any()
        }
        out["source_label_counts_note"] = "test split: item counts only (labels unseen)"
    else:
        out["source_label_counts"] = {"all": _label_counts(df)}
    return out


def near_duplicates(
    df: pd.DataFrame, image_cache: Path, image_root: Path, max_distance: int
) -> dict | None:
    from ppc.features.extract import inputs

    rows, files = inputs(df, "image", image_cache, image_root)
    if not files:
        return None
    hashes = [neardup.dhash(f) for f in files]
    return neardup.report(
        rows["item_id"].astype(str).tolist(),
        [None if pd.isna(s) else str(s) for s in rows["split"]],
        rows["group_id"].astype(str).tolist(),
        hashes,
        max_distance,
    )


def licences(names: Sequence[str], path: Path | None = None) -> dict:
    path = path or LICENCES
    table = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    out = {n: table.get(n, {"licence": "to_check", "note": f"no entry in {path}"}) for n in names}
    open_items = [
        f"{n}.{k}" for n, v in out.items() for k, val in v.items() if str(val) == "to_check"
    ]
    return {"datasets": out, "to_check": open_items}


def audit(
    paths: Sequence[str | Path],
    image_cache: Path | None = None,
    image_root: Path = Path("."),
    max_distance: int = neardup.MAX_DISTANCE,
) -> dict:
    result: dict = {"provenance": runtime.provenance(), "datasets": {}}
    for p in paths:
        df = manifest.read(p)
        name = str(df["dataset"].iloc[0]) if len(df) else Path(p).stem
        entry = {"manifest": str(p), **audit_one(df)}
        if image_cache is not None:
            nd = near_duplicates(df, image_cache, image_root, max_distance)
            entry["images"]["near_duplicates"] = nd or "no cached images found"
        result["datasets"][name] = entry
    result["licences"] = licences(list(result["datasets"]))
    return result


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifests", nargs="+")
    ap.add_argument("--out", default="results/p1/audit.json")
    ap.add_argument("--image-cache", help="local image cache: enables near-duplicate search")
    ap.add_argument("--image-root", default=".")
    ap.add_argument("--max-distance", type=int, default=neardup.MAX_DISTANCE)
    a = ap.parse_args(argv)
    cache = Path(a.image_cache) if a.image_cache else None
    res = audit(a.manifests, cache, Path(a.image_root), a.max_distance)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=2, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    main()
