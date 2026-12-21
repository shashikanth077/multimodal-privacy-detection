"""Data and annotation validation for labels-v1 (D-096): one report, nothing dropped.

Checks
  manifests   duplicate post ids, missing captions, missing image references, image files
              missing under --image-root (PRISM), several posts sharing one image
  sheets      every annotation sheet given: schema post-labels-v2 rules (values, severity and
              evidence consistency, ids, timestamps, duplicates), and that each row's
              image and caption are the manifest's (image-caption pairing)
  leakage     a profile, an image (SHA-256 / image_id) or a caption in two splits, within
              and across datasets (only on manifests that carry a split)
  conflicts   with --a/--b(/--adjudication): every A/B conflict must have an adjudication row

Errors make the exit code 1; warnings are reported only. Invalid records are listed, never
removed. Test-split rows are checked for ids and leakage only: their labels are not read.

Run:
  uv run python -m ppc.labels.validate --manifest data/manifests/prism_raw.parquet \
      --image-root data/raw/PRISM --sheet data/annotations/a.csv \
      --out results/p1/validation.json
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from ppc import runtime
from ppc.data import manifest
from ppc.labels import annotate, schema


def check_manifest(df: pd.DataFrame, name: str, image_root: Path | None = None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    dup = sorted(df.loc[df["item_id"].duplicated(keep=False), "item_id"].astype(str).unique())
    if dup:
        errors.append(f"{name}: {len(dup)} duplicate post ids, e.g. {dup[:5]}")
    no_cap = df["caption"].isna() | (df["caption"].astype(str).str.strip() == "")
    no_img = df["image_url"].isna() | (df["image_url"].astype(str).str.strip() == "")
    post_level = (df["unit"] == "post").any()
    if post_level and no_cap.any():
        warnings.append(f"{name}: {int(no_cap.sum())} posts without a caption (not annotatable)")
    if no_img.any():
        warnings.append(f"{name}: {int(no_img.sum())} items without an image reference")
    missing_files: list[str] = []
    if image_root is not None:
        for ref in df.loc[~no_img, "image_url"].astype(str):
            if not ref.startswith(("http://", "https://")) and not (image_root / ref).is_file():
                missing_files.append(ref)
        if missing_files:
            errors.append(
                f"{name}: {len(missing_files)} image files missing under {image_root}, "
                f"e.g. {missing_files[:5]}"
            )
    sha = df["image_sha256"].dropna()
    shared = sha[sha.duplicated(keep=False)]
    if len(shared):
        warnings.append(f"{name}: {shared.nunique()} images used by more than one item")
    return {
        "items": len(df),
        "duplicate_post_ids": len(dup),
        "missing_caption": int(no_cap.sum()),
        "missing_image_reference": int(no_img.sum()),
        "missing_image_files": None if image_root is None else len(missing_files),
        "images_shared_by_items": int(shared.nunique()),
        "errors": errors,
        "warnings": warnings,
    }


def check_leakage(frames: dict[str, pd.DataFrame]) -> dict:
    """Profiles, images and captions that sit in two splits (over all given manifests)."""
    parts = []
    for name, df in frames.items():
        d = df[df["split"].notna()]
        if d.empty:
            continue
        parts.append(
            pd.DataFrame(
                {
                    "dataset": name,
                    "split": d["split"].astype(str),
                    "profile": name + ":" + d["group_id"].astype(str),
                    "image": d["image_sha256"].astype("string"),
                    "caption": d["caption"].astype("string").str.strip().str.lower(),
                }
            )
        )
    if not parts:
        return {"checked": False, "reason": "no manifest carries a split yet", "errors": []}
    all_ = pd.concat(parts, ignore_index=True)
    out: dict = {"checked": True, "errors": [], "warnings": []}
    for key, level in (("profile", "errors"), ("image", "errors"), ("caption", "warnings")):
        d = all_.dropna(subset=[key])
        if key == "caption":
            d = d[d[key] != ""]
        n_splits = d.groupby(key)["split"].nunique()
        leaked = sorted(n_splits[n_splits > 1].index.astype(str))
        out[f"{key}s_in_two_splits"] = len(leaked)
        if leaked:
            shown = leaked[:3] if key != "caption" else [f"{len(leaked)} captions"]
            out[level].append(f"{len(leaked)} {key}s appear in more than one split: {shown}")
    return out


def check_sheet(sheet: pd.DataFrame, name: str, manifest_df: pd.DataFrame | None) -> dict:
    rep = annotate.validate(sheet, allow_incomplete=True)
    errors = [f"{name}: {p}" for p in rep["problems"]]
    warnings = [f"{name}: {w}" for w in rep["warnings"]]
    if manifest_df is not None:
        m = manifest_df.set_index("item_id")
        unknown = sorted(set(sheet["post_id"]) - set(m.index))
        if unknown:
            errors.append(f"{name}: {len(unknown)} posts not in the manifest, e.g. {unknown[:5]}")
        known = sheet[sheet["post_id"].isin(m.index)]
        bad_pair = [
            r["post_id"]
            for _, r in known.iterrows()
            if str(m.at[r["post_id"], "image_url"]) != r["image"]
            or schema.caption_id(str(m.at[r["post_id"], "caption"])) != r["caption_id"]
        ]
        if bad_pair:
            errors.append(
                f"{name}: {len(bad_pair)} rows whose image or caption differ from the manifest "
                f"(pairing), e.g. {bad_pair[:5]}"
            )
    not_done = rep["posts"] - rep["annotated"]
    if not_done:
        warnings.append(f"{name}: {not_done} of {rep['posts']} posts not annotated yet")
    return {"summary": {k: v for k, v in rep.items() if k not in ("problems", "warnings")},
            "errors": errors, "warnings": warnings}  # fmt: skip


def check_conflicts(a: pd.DataFrame, b: pd.DataFrame, adj: pd.DataFrame | None) -> dict:
    annotate.check_independent(a, b)
    conf = annotate.conflicts(a, b)
    adjudicated = set() if adj is None else set(adj["post_id"])
    open_ = sorted(set(conf["post_id"]) - adjudicated)
    return {
        "conflicting_labels": len(conf),
        "conflicting_posts": int(conf["post_id"].nunique()) if len(conf) else 0,
        "unresolved_posts": len(open_),
        "errors": [f"{len(open_)} A/B conflicts not adjudicated, e.g. {open_[:5]}"]
        if open_
        else [],
    }


def run(
    manifests: Sequence[str | Path],
    sheets: Sequence[str | Path] = (),
    image_root: str | Path | None = None,
    a: str | Path | None = None,
    b: str | Path | None = None,
    adjudication: str | Path | None = None,
) -> dict:
    frames = {Path(p).stem: manifest.read(p) for p in manifests}
    root = Path(image_root) if image_root else None
    rep: dict = {"provenance": runtime.provenance(), "manifests": {}, "sheets": {}}
    for name, df in frames.items():
        is_prism = (df["dataset"] == "prism").any()
        rep["manifests"][name] = check_manifest(df, name, root if is_prism else None)
    rep["leakage"] = check_leakage(frames)
    every = pd.concat(frames.values(), ignore_index=True) if frames else None
    for p in sheets:
        rep["sheets"][str(p)] = check_sheet(schema.read(p), Path(p).name, every)
    if a and b:
        adj = schema.read(adjudication) if adjudication and Path(adjudication).exists() else None
        rep["conflicts"] = check_conflicts(schema.read(a), schema.read(b), adj)
    sections = [*rep["manifests"].values(), rep["leakage"], *rep["sheets"].values()]
    if "conflicts" in rep:
        sections.append(rep["conflicts"])
    rep["errors"] = [e for s in sections for e in s.get("errors", [])]
    rep["warnings"] = [w for s in sections for w in s.get("warnings", [])]
    rep["valid"] = not rep["errors"]
    return rep


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", action="append", default=[], required=True)
    ap.add_argument("--sheet", action="append", default=[])
    ap.add_argument("--image-root", default=None)
    ap.add_argument("--a", default=None)
    ap.add_argument("--b", default=None)
    ap.add_argument("--adjudication", default=None)
    ap.add_argument("--out", default=None)
    x = ap.parse_args(argv)
    rep = run(x.manifest, x.sheet, x.image_root, x.a, x.b, x.adjudication)
    text = json.dumps(rep, indent=2, ensure_ascii=False)
    if x.out:
        Path(x.out).parent.mkdir(parents=True, exist_ok=True)
        Path(x.out).write_text(text + "\n")
    print(text)
    raise SystemExit(0 if rep["valid"] else 1)


if __name__ == "__main__":
    main()
