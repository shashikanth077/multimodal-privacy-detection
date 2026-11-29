"""FineViP loader → raw image-level manifest (Phase 1, week 3).

Source: https://github.com/aiprivacygroup-member1/FineViP (annotations CC BY-NC-SA 4.0;
images keep their original licences and are NOT redistributed). Expected files in the
downloaded release folder (format verified against the repository on 2026-11-29):

    annotations.csv         image_id + 23 binary label columns (Public + 11 categories x H/L)
    urls.csv                image_id,url  (17,670 released URLs of 24,783 images)
    splits/all_splits.csv   image_id,split  (official train / val / test)
    label_definition.csv    label_id,column_name,display_name,risk_level,category,definition,...

Every annotated image becomes one manifest row: unit = image, group = image_id, source
labels = the label columns set to 1 (e.g. "Minors-H"), target labels empty until the
mapping table is filled (D-006). Images without a released URL are kept with image_url
null so counts match the paper; downstream steps drop them (D-017).

The official split is kept (D-021). Only item counts per split are reported — never label
counts of the test split.

Run:
  uv run python -m ppc.data.finevip build <finevip_dir> data/manifests/finevip_raw.parquet
  uv run python -m ppc.data.finevip inventory <finevip_dir> results/p1/label_inventory_finevip.csv
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from ppc import runtime
from ppc.data import manifest

CATEGORIES = [
    "Personal Information",
    "Financial Information",
    "Health Condition",
    "Sensitive Behaviors",
    "Personal Space",
    "Sensitive Occupations",
    "Sensitive Location",
    "Sensitive Relationships",
    "Sensitive Interests",
    "Religious Beliefs",
    "Minors",
]
PUBLIC = "Public"
LABELS = [PUBLIC] + [f"{c}-{r}" for r in ("H", "L") for c in CATEGORIES]
OFFICIAL_SPLITS = {"train", "val", "test"}


class FineViPError(ValueError):
    """The release folder does not match the documented FineViP format."""


def _read_csv(root: Path, rel: str) -> pd.DataFrame:
    path = root / rel
    if not path.exists():
        raise FineViPError(f"missing {rel} in {root} (download the FineViP release first)")
    return pd.read_csv(path, dtype={"image_id": "string"})


def load_tables(root: str | Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read and check annotations, urls and the official split."""
    root = Path(root)
    ann = _read_csv(root, "annotations.csv")
    urls = _read_csv(root, "urls.csv")
    splits = _read_csv(root, "splits/all_splits.csv")

    cols = [c for c in ann.columns if c != "image_id"]
    if set(cols) != set(LABELS):
        raise FineViPError(
            f"unexpected label columns: missing {sorted(set(LABELS) - set(cols))}, "
            f"extra {sorted(set(cols) - set(LABELS))}"
        )
    if ann["image_id"].isna().any() or ann["image_id"].duplicated().any():
        raise FineViPError("annotations.csv: image_id must be present and unique")
    values = set(pd.unique(ann[LABELS].to_numpy().ravel()))
    if not values <= {0, 1}:
        raise FineViPError(f"label columns must be 0/1, found {sorted(values)}")
    if urls["image_id"].duplicated().any():
        raise FineViPError("urls.csv: duplicate image_id")
    if not set(urls["image_id"]) <= set(ann["image_id"]):
        raise FineViPError("urls.csv lists image ids that have no annotation")
    if set(splits["split"].dropna()) - OFFICIAL_SPLITS:
        raise FineViPError(f"unknown split names: {set(splits['split']) - OFFICIAL_SPLITS}")
    if splits["image_id"].duplicated().any():
        raise FineViPError("all_splits.csv: an image is in more than one split")
    if set(splits["image_id"]) != set(ann["image_id"]):
        raise FineViPError("all_splits.csv does not cover exactly the annotated images")
    return ann, urls, splits


def to_manifest(ann: pd.DataFrame, urls: pd.DataFrame, splits: pd.DataFrame) -> pd.DataFrame:
    df = ann.merge(urls, on="image_id", how="left").merge(splits, on="image_id", how="left")
    labels = df[LABELS].astype(bool)
    source_labels = [
        [lbl for lbl, on in zip(LABELS, row, strict=True) if on] for row in labels.to_numpy()
    ]
    return pd.DataFrame(
        {
            "item_id": "finevip:" + df["image_id"],
            "dataset": "finevip",
            "group_id": df["image_id"],  # one image = one group (FineViP is image-only)
            "post_id": pd.NA,
            "image_url": df["url"],
            "image_sha256": pd.NA,  # filled when the image is fetched to the local cache
            "caption": pd.NA,
            "unit": "image",
            "synthetic": False,
            "source_labels": source_labels,
            "labels": [[] for _ in range(len(df))],  # target categories: after D-006
            "split": df["split"],
        }
    )


def quality_report(ann: pd.DataFrame, urls: pd.DataFrame, splits: pd.DataFrame) -> dict:
    """Counts for the audit. Label counts are over all images (as the release publishes);
    per split, only item counts are given, so the test labels stay unseen."""
    lab = ann.set_index("image_id")[LABELS].astype(bool)
    both = {c: int((lab[f"{c}-H"] & lab[f"{c}-L"]).sum()) for c in CATEGORIES}
    concrete = lab.drop(columns=[PUBLIC]).any(axis=1)
    with_url = set(urls["image_id"])
    per_split = (
        splits.assign(has_url=splits["image_id"].isin(with_url))
        .groupby("split")["has_url"]
        .agg(images="size", with_url="sum")
    )
    return {
        "images": len(ann),
        "images_with_url": len(with_url),
        "images_without_url": len(ann) - len(with_url),
        "per_split": {
            s: {"images": int(r["images"]), "with_url": int(r["with_url"])}
            for s, r in per_split.iterrows()
        },
        "label_positives_all_images": {c: int(lab[c].sum()) for c in LABELS},
        "images_without_any_label": int((~lab.any(axis=1)).sum()),
        "public_and_concrete_label": int((lab[PUBLIC] & concrete).sum()),
        "high_and_low_same_category": {c: n for c, n in both.items() if n},
        "mean_labels_per_image": round(float(lab.sum(axis=1).mean()), 4),
    }


def inventory(root: str | Path) -> pd.DataFrame:
    """Label inventory rows (plan step 1) from label_definition.csv, with unit = image."""
    defs = _read_csv(Path(root), "label_definition.csv")
    need = {"column_name", "risk_level", "category", "definition"}
    if need - set(defs.columns):
        raise FineViPError(f"label_definition.csv lacks {sorted(need - set(defs.columns))}")
    out = defs[["column_name", "category", "risk_level", "definition"]].rename(
        columns={"column_name": "source_label", "risk_level": "instance_risk_level"}
    )
    out.insert(0, "source_dataset", "finevip")
    out.insert(2, "unit", "image")
    return out


def source_version(root: str | Path) -> dict:
    """Which FineViP release was read: upstream commit if cloned with git, else file hashes."""
    root = Path(root)
    sha = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    files = ("annotations.csv", "urls.csv", "splits/all_splits.csv")
    return {
        "repository": "https://github.com/aiprivacygroup-member1/FineViP",
        "commit": sha.stdout.strip() if sha.returncode == 0 else None,
        "files_sha256": {f: manifest.file_sha256(root / f) for f in files if (root / f).exists()},
    }


def build(root: str | Path, out: str | Path, report_path: str | Path | None = None) -> dict:
    ann, urls, splits = load_tables(root)
    sha = manifest.write(to_manifest(ann, urls, splits), out)
    manifest.record_hash(out)
    rep = {
        "provenance": runtime.provenance(),
        "source": source_version(root),
        "manifest": str(out),
        "sha256": sha,
        **quality_report(ann, urls, splits),
    }
    if report_path:
        Path(report_path).parent.mkdir(parents=True, exist_ok=True)
        Path(report_path).write_text(json.dumps(rep, indent=2) + "\n")
    return rep


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="annotations + urls + official split → manifest")
    b.add_argument("root")
    b.add_argument("out")
    b.add_argument("--report", default="results/p1/finevip_load.json")
    i = sub.add_parser("inventory", help="label inventory CSV from label_definition.csv")
    i.add_argument("root")
    i.add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(json.dumps(build(a.root, a.out, a.report), indent=2))
    else:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        inventory(a.root).to_csv(a.out, index=False, lineterminator="\n")
        print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
