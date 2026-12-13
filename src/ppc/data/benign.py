"""Harmless-image lists as manifests: extra negatives for the interim image model (D-084).

FineViP is a privacy dataset: about 89% of its images carry a private label, so a model
trained and calibrated on it alone rarely sees an ordinary photo with nothing private in it.
This loader turns a list of images that an external dataset marks as public/harmless
(PrivacyAlert "public", VISPR images without a private attribute) into a manifest whose rows
are labelled `Public` only. They then act as negatives in every category.

Input: a CSV you prepare from the dataset's own release, under its access conditions:

    id,url,split,source,label
    12345,https://…/12345.jpg,train,privacyalert,public

- `split` is the dataset's own split (train / val / test); test rows are kept in the manifest
  but never read before `policy-v1.0` (guard, D-038).
- only rows whose `label` is `public` are kept; every other row is dropped and counted, so a
  private image can never enter as a negative.
- `source` must be a dataset name the manifest schema knows (privacyalert, vispr).

  python -m ppc.data.benign build benign.csv data/manifests/benign_raw.parquet
  python -m ppc.data.images fetch data/manifests/benign_raw.parquet \
      data/manifests/benign_fetched.parquet --report results/interim/benign_fetch.json
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from ppc import runtime
from ppc.data import manifest

SOURCES = frozenset({"privacyalert", "vispr"})
REQUIRED = ("id", "url", "split", "source", "label")
PUBLIC = "Public"


def build(csv: Path) -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(csv, dtype=str, keep_default_na=False)
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise ValueError(f"{csv}: missing columns {missing}; expected {list(REQUIRED)}")
    raw["label"] = raw["label"].str.strip().str.lower()
    raw["source"] = raw["source"].str.strip().str.lower()
    bad = sorted(set(raw["source"]) - SOURCES)
    if bad:
        raise ValueError(f"unknown source(s) {bad}; expected one of {sorted(SOURCES)}")
    keep = raw[raw["label"] == "public"].copy()
    keep = keep[keep["url"].str.startswith(("http://", "https://"))]
    df = pd.DataFrame(
        {
            "item_id": keep["source"] + ":" + keep["id"],
            "dataset": keep["source"],
            "group_id": keep["source"] + ":" + keep["id"],
            "post_id": None,
            "image_url": keep["url"],
            "image_sha256": None,
            "caption": None,
            "unit": "image",
            "synthetic": False,
            "source_labels": [[PUBLIC]] * len(keep),
            "labels": [[]] * len(keep),
            "split": keep["split"].str.strip().str.lower(),
        }
    )
    manifest.validate(df)
    rep = {
        "rows_in": len(raw),
        "kept_public": len(df),
        "dropped_not_public": int((raw["label"] != "public").sum()),
        "dropped_no_url": int(((raw["label"] == "public").sum()) - len(df)),
        "per_source_split": {
            f"{s}/{sp}": int(n) for (s, sp), n in df.groupby(["dataset", "split"]).size().items()
        },
    }
    return df, rep


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("csv")
    b.add_argument("out")
    b.add_argument("--report", default="results/interim/benign_build.json")
    a = ap.parse_args(argv)
    df, rep = build(Path(a.csv))
    sha = manifest.write(df, a.out)
    rep = {"provenance": runtime.provenance(), "manifest": a.out, "sha256": sha, **rep}
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
