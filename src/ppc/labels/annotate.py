"""Annotation sheets for the post-level subset (Phase 1, weeks 6-7).

Sheet format (CSV, one row per post; open it in tools/annotator.html or a spreadsheet):
    item_id, image, caption, labels, evidence, disagreement, unsure, notes
  labels       target categories, ';'-separated ('' = none of them)
  evidence     one 'category=image|caption|both' entry per label, ';'-separated
  disagreement 1 if image and caption point in different directions (D-019)
  unsure       1 if the annotator could not decide (discussed, never silently resolved)

Rules enforced here (docs/annotation-guide.md, D-016, D-026):
- sheets never contain profile attributes or another annotator's labels (blind);
- row order is shuffled with a fixed seed, so posts of one person are not seen together;
- annotator B gets a stratified sample of A's items: rare categories are over-represented;
- the pilot (D-092) is a small random batch labelled before the full sheet, by A, by B and
  by A again days later (retest), each copy shuffled differently; its posts never enter B's
  blind sample, because B has already seen and discussed them.

Run:
  uv run python -m ppc.labels.annotate sheet data/manifests/prism_raw.parquet data/annotations/a.csv
  uv run python -m ppc.labels.annotate validate data/annotations/a.csv \
      --mapping data/label_mapping.csv
  uv run python -m ppc.labels.annotate pilot data/annotations/sheet_a_blank.csv \
      data/annotations/pilot --n 40
  uv run python -m ppc.labels.annotate sample data/annotations/a.csv data/annotations/b.csv \
      --n 200 --exclude data/annotations/pilot/pilot_a_blank.csv
  uv run python -m ppc.labels.annotate reference a.csv b.csv adjudication.csv reference.csv
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from ppc.data import manifest
from ppc.labels.mapping import MappingTable

COLUMNS = ["item_id", "image", "caption", "labels", "evidence", "disagreement", "unsure", "notes"]
SOURCES = {"image", "caption", "both"}
SEED = 20261130


def split_list(v: object) -> list[str]:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return []
    return [x.strip() for x in str(v).split(";") if x.strip()]


def read_sheet(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"{path}: missing columns {sorted(missing)}")
    return df[COLUMNS]


def write_sheet(df: pd.DataFrame, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df[COLUMNS].to_csv(path, index=False, lineterminator="\n")


def make_sheet(manifest_paths: Sequence[str | Path], seed: int = SEED) -> pd.DataFrame:
    """Blank sheet for annotator A: post-level items only, no profile hints, shuffled."""
    frames = [manifest.read(p) for p in manifest_paths]
    df = pd.concat(frames, ignore_index=True)
    df = df[df["caption"].notna() & df["image_url"].notna()]
    sheet = pd.DataFrame(
        {
            "item_id": df["item_id"].astype(str),
            "image": df["image_url"].astype(str),
            "caption": df["caption"].astype(str),
        }
    )
    for c in COLUMNS[3:]:
        sheet[c] = ""
    return sheet.sample(frac=1.0, random_state=seed).reset_index(drop=True)


def validate(sheet: pd.DataFrame, categories: Sequence[str] = ()) -> dict:
    """Check a filled sheet. Returns counts and a list of problems (empty = valid)."""
    cats = set(categories)
    problems: list[str] = []
    for _, r in sheet.iterrows():
        labels = split_list(r["labels"])
        ev = {}
        for e in split_list(r["evidence"]):
            if "=" not in e:
                problems.append(f"{r['item_id']}: evidence entry {e!r} is not category=source")
                continue
            k, v = (x.strip() for x in e.split("=", 1))
            ev[k] = v
            if v not in SOURCES:
                problems.append(f"{r['item_id']}: evidence source {v!r} not in {sorted(SOURCES)}")
        if cats and set(labels) - cats:
            problems.append(f"{r['item_id']}: unknown categories {sorted(set(labels) - cats)}")
        if set(labels) != set(ev):
            problems.append(f"{r['item_id']}: every label needs exactly one evidence entry")
        for flag in ("disagreement", "unsure"):
            if r[flag] not in ("", "0", "1"):
                problems.append(f"{r['item_id']}: {flag} must be empty, 0 or 1")
    counts = Counter(lbl for v in sheet["labels"] for lbl in split_list(v))
    return {
        "items": len(sheet),
        "items_with_labels": int(sheet["labels"].map(bool).sum()),
        "unsure": int((sheet["unsure"] == "1").sum()),
        "disagreement_flagged": int((sheet["disagreement"] == "1").sum()),
        "label_counts": dict(sorted(counts.items())),
        "problems": problems,
    }


PILOT_COPIES = ("pilot_a", "pilot_b", "pilot_a_retest")


def pilot_sheets(sheet: pd.DataFrame, n: int = 40, seed: int = SEED) -> dict[str, pd.DataFrame]:
    """Blank pilot sheets (D-092): the same `n` random posts for A, B and A's retest, each in
    its own order so the retest is not a copy of the first pass. Labels are always blank."""
    if not 0 < n <= len(sheet):
        raise ValueError(f"pilot size {n} must be between 1 and {len(sheet)}")
    base = sheet.sample(n=n, random_state=seed + 100).copy()
    for c in COLUMNS[3:]:
        base[c] = ""
    return {
        name: base.sample(frac=1.0, random_state=seed + 101 + k).reset_index(drop=True)
        for k, name in enumerate(PILOT_COPIES)
    }


def stratified_sample(
    sheet_a: pd.DataFrame,
    n: int = 200,
    per_category: int = 10,
    seed: int = SEED,
    exclude: Sequence[str] = (),
) -> pd.DataFrame:
    """Blank sheet for annotator B: up to `per_category` positives of every category
    (rare ones first), then random items up to n. Never includes A's labels, and never an
    item in `exclude` (the pilot posts B has already seen)."""
    rng = random.Random(seed)
    sheet_a = sheet_a[~sheet_a["item_id"].isin(set(exclude))]
    by_cat: dict[str, list[str]] = {}
    for _, r in sheet_a.iterrows():
        for c in split_list(r["labels"]):
            by_cat.setdefault(c, []).append(r["item_id"])
    chosen: list[str] = []
    for cat in sorted(by_cat, key=lambda c: (len(by_cat[c]), c)):
        pool = sorted(set(by_cat[cat]) - set(chosen))
        rng.shuffle(pool)
        chosen += pool[:per_category]
    rest = sorted(set(sheet_a["item_id"]) - set(chosen))
    rng.shuffle(rest)
    chosen += rest[: max(0, n - len(chosen))]
    b = sheet_a[sheet_a["item_id"].isin(chosen)].copy()
    for c in COLUMNS[3:]:
        b[c] = ""
    return b.sample(frac=1.0, random_state=seed + 1).reset_index(drop=True)


def reference(
    a: pd.DataFrame, b: pd.DataFrame, adjudication: pd.DataFrame | None
) -> tuple[pd.DataFrame, dict]:
    """Reference labels: A's labels, replaced by the adjudicated labels wherever A and B
    disagree. Every disagreement must be adjudicated."""
    a_lab = {r.item_id: set(split_list(r.labels)) for r in a.itertuples()}
    b_lab = {r.item_id: set(split_list(r.labels)) for r in b.itertuples()}
    disagree = sorted(i for i in b_lab if i in a_lab and a_lab[i] != b_lab[i])
    adj = {} if adjudication is None else {r.item_id: r for r in adjudication.itertuples()}
    missing = [i for i in disagree if i not in adj]
    if missing:
        raise ValueError(f"{len(missing)} disagreements not adjudicated, e.g. {missing[:5]}")
    ref = a.copy().set_index("item_id")
    for i, r in adj.items():
        ref.loc[i, "labels"] = r.labels
        ref.loc[i, "evidence"] = r.evidence
    return ref.reset_index()[COLUMNS], {
        "items": len(ref),
        "double_annotated": len(set(a_lab) & set(b_lab)),
        "disagreements": len(disagree),
        "adjudicated": len(adj),
    }


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("manifests", nargs="+")
    s.add_argument("out")
    v = sub.add_parser("validate")
    v.add_argument("sheet")
    v.add_argument("--mapping", default="data/label_mapping.csv")
    m = sub.add_parser("sample")
    m.add_argument("sheet_a")
    m.add_argument("out")
    m.add_argument("--n", type=int, default=200)
    m.add_argument("--per-category", type=int, default=10)
    m.add_argument("--exclude", action="append", default=[], help="sheet whose posts to skip")
    pl = sub.add_parser("pilot")
    pl.add_argument("sheet")
    pl.add_argument("out_dir")
    pl.add_argument("--n", type=int, default=40)
    r = sub.add_parser("reference")
    for x in ("a", "b", "adjudication", "out"):
        r.add_argument(x)
    a = ap.parse_args(argv)
    if a.cmd == "sheet":
        sheet = make_sheet(a.manifests)
        write_sheet(sheet, a.out)
        print(f"wrote {a.out}: {len(sheet)} posts")
    elif a.cmd == "validate":
        cats = MappingTable.load(a.mapping).categories if Path(a.mapping).exists() else []
        res = validate(read_sheet(a.sheet), cats)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        raise SystemExit(1 if res["problems"] else 0)
    elif a.cmd == "sample":
        skip = [i for x in a.exclude for i in read_sheet(x)["item_id"]]
        b = stratified_sample(read_sheet(a.sheet_a), a.n, a.per_category, exclude=skip)
        write_sheet(b, a.out)
        print(f"wrote {a.out}: {len(b)} posts for annotator B (blind, {len(set(skip))} excluded)")
    elif a.cmd == "pilot":
        for name, df in pilot_sheets(read_sheet(a.sheet), a.n).items():
            write_sheet(df, Path(a.out_dir) / f"{name}_blank.csv")
        print(f"wrote {a.out_dir}: {a.n} pilot posts x {len(PILOT_COPIES)} copies (blind)")
    else:
        adj = read_sheet(a.adjudication) if Path(a.adjudication).exists() else None
        ref, rep = reference(read_sheet(a.a), read_sheet(a.b), adj)
        write_sheet(ref, a.out)
        print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
