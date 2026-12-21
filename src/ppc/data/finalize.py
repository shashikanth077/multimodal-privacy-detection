"""Build the final, split manifests (Phase 1, week 8) — the files frozen as splits-v1.

Inputs: raw manifests, the filled mapping table (labels-v1) and the reference annotations.
- FineViP: target labels = mapping applied to its image labels; official split kept
  (D-021); rows without an image are dropped (D-017) when --require-image is set.
- PRISM: only annotated posts; target labels = the categories the reference marks "1"
  (post-level evidence, never profile targets); split by person with the frozen seed (D-015).
  A post whose reference still has a "null" (not assessable) label is left out and listed in
  the report: null is never turned into a negative (D-096), and the models have no
  missing-label masking yet.
Both datasets must have every source label in the mapping table, and no group may appear
in two splits. The report gives item counts per split, positives per category for train
and val only, and the D-020 check (high-risk categories with < 20 validation positives).

Run: uv run python -m ppc.data.finalize --config configs/data/splits.yaml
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
from ppc.data import manifest, split
from ppc.labels import schema
from ppc.labels.mapping import MappingTable

MIN_VAL_POSITIVES = 20


class FinalizeError(ValueError):
    pass


def finevip_final(df: pd.DataFrame, table: MappingTable, require_image: bool) -> pd.DataFrame:
    if missing := table.unmapped("finevip", {x for v in df["source_labels"] for x in v}):
        raise FinalizeError(f"finevip labels without mapping row: {missing}")
    out = df.copy()
    if require_image:  # fetched manifest: needs a cached image; raw manifest: needs a URL
        has = out["image_sha256"] if out["image_sha256"].notna().any() else out["image_url"]
        out = out[has.notna()]
    out["labels"] = [table.apply("finevip", v) for v in out["source_labels"]]
    return out


def prism_final(
    df: pd.DataFrame, table: MappingTable, ref: pd.DataFrame, seed: int, ratios: Sequence[float]
) -> tuple[pd.DataFrame, dict]:
    if missing := table.unmapped("prism", {x for v in df["source_labels"] for x in v}):
        raise FinalizeError(f"prism attributes without mapping row: {missing}")
    if problems := schema.check_taxonomy(table.categories):
        raise FinalizeError("; ".join(problems))
    if ref["post_id"].duplicated().any():
        raise FinalizeError("reference has duplicate post ids")
    bad = {r["post_id"]: p for _, r in ref.iterrows() if (p := schema.row_problems(r))}
    if bad:
        first = next(iter(bad.items()))
        raise FinalizeError(f"{len(bad)} invalid reference rows, e.g. {first[0]}: {first[1][:2]}")
    nulls = sorted(r["post_id"] for _, r in ref.iterrows() if schema.not_assessable(r))
    labels = {
        r["post_id"]: sorted(schema.positives(r))
        for _, r in ref.iterrows()
        if r["post_id"] not in nulls
    }
    unknown_posts = sorted(set(ref["post_id"]) - set(df["item_id"]))
    if unknown_posts:
        raise FinalizeError(f"reference posts not in the manifest: {unknown_posts[:5]}")
    out = df[df["item_id"].isin(labels)].copy()
    out["labels"] = out["item_id"].map(labels)
    return split.assign(out, seed=seed, ratios=ratios), {
        "reference_posts": len(ref),
        "excluded_not_assessable": len(nulls),
        "excluded_not_assessable_ids": nulls,
    }


def report(frames: dict[str, pd.DataFrame], table: MappingTable) -> dict:
    rep: dict = {"provenance": runtime.provenance(), "datasets": {}, "warnings": []}
    for name, df in frames.items():
        if leaked := split.leaked_groups(df):
            raise FinalizeError(f"{name}: groups in two splits: {leaked[:5]}")
        d: dict = {"splits": split.summary(df), "positives": {}}
        for s in ("train", "val"):
            part = df[df["split"] == s]
            d["positives"][s] = dict(sorted(Counter(c for v in part["labels"] for c in v).items()))
        rep["datasets"][name] = d
        for cat, tier in table.tiers.items():
            n = d["positives"].get("val", {}).get(cat, 0)
            if tier == "high" and n < MIN_VAL_POSITIVES:
                rep["warnings"].append(
                    f"D-020: {name} has only {n} val positives for high-risk {cat}"
                )
    return rep


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default="configs/data/splits.yaml")
    ap.add_argument("--mapping", default="data/label_mapping.csv")
    ap.add_argument("--finevip", default="data/manifests/finevip_fetched.parquet")
    ap.add_argument("--prism", default="data/manifests/prism_raw.parquet")
    ap.add_argument("--reference", default="data/annotations/reference.csv")
    ap.add_argument("--out-dir", default="data/manifests")
    ap.add_argument("--report", default="results/p1/splits_report.json")
    ap.add_argument("--keep-missing-images", action="store_true")
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(a.config).read_text())
    table = MappingTable.load(a.mapping)
    prism, prism_rep = prism_final(
        manifest.read(a.prism), table, schema.read(a.reference), int(cfg["seed"]), cfg["ratios"]
    )
    frames = {
        "finevip": finevip_final(manifest.read(a.finevip), table, not a.keep_missing_images),
        "prism": prism,
    }
    rep = report(frames, table)
    rep["prism_reference"] = prism_rep
    out = Path(a.out_dir)
    rep["manifests"] = {}
    for name, df in frames.items():
        p = out / f"{name}_final.parquet"
        rep["manifests"][str(p)] = manifest.write(df, p)
        manifest.record_hash(p)
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))
    if rep["warnings"]:
        print("\n".join(["", "Resolve D-020 before freezing:", *rep["warnings"]]))


if __name__ == "__main__":
    main()
