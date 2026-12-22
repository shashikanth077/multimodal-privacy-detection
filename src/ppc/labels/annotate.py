"""Annotation sheets for the post-level subset (Phase 1), schema post-labels-v2 (D-096).

The sheet format is defined in `ppc.labels.schema` and docs/annotation-schema.md: one row
per post, five categories C1-C5 each "1" / "0" / "null", plus severity, evidence source,
flags, notes, annotator id and timestamp. Open a sheet in tools/annotator.html.

Rules enforced here (docs/annotation-guide.md, D-016, D-026, D-092):
- only eligible posts: an image reference and a non-empty caption (every exclusion counted);
- sheets never contain profile attributes, model scores or another annotator's labels;
- row order is shuffled with a fixed seed, so posts of one person are not seen together;
- the pilot is the same seeded random posts for A, B and A's retest, each in its own order;
  its posts never enter B's blind sample;
- annotator B gets a stratified sample of A's posts: rare categories are over-represented;
- the reference is A's labels with every A/B difference adjudicated; "null" stays "null".

Run:
  uv run python -m ppc.labels.annotate sheet data/manifests/prism_raw.parquet \
      data/annotations/sheet_a_blank.csv
  uv run python -m ppc.labels.annotate pilot data/annotations/sheet_a_blank.csv \
      data/annotations/pilot --n 40
  uv run python -m ppc.labels.annotate validate data/annotations/a.csv
  uv run python -m ppc.labels.annotate sample data/annotations/a.csv \
      data/annotations/sheet_b_blank.csv --n 200 \
      --exclude data/annotations/pilot/pilot_ids.csv
  uv run python -m ppc.labels.annotate conflicts a.csv b.csv conflicts.csv adjudication_blank.csv
  uv run python -m ppc.labels.annotate reference a.csv b.csv adjudication.csv reference.csv
  uv run python -m ppc.labels.annotate retest data/annotations/a.csv \
      data/annotations/retest_a_blank.csv --n 20        # drift check (D-118)
  uv run python -m ppc.labels.annotate reasons data/annotations/conflicts.csv \
      --out results/p1/conflict_reasons.json           # why A and B differed (D-118)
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
from ppc.labels import schema
from ppc.labels.schema import CATEGORIES

SEED = 20261130
PILOT_COPIES = ("pilot_a", "pilot_b", "pilot_a_retest")
# why A and B differed, written in conflicts.csv during adjudication (D-118)
REASONS = ("guide_gap", "slip", "ambiguous")
NOT_INDEPENDENT = {"adjudicated", "reference"}

read_sheet = schema.read
write_sheet = schema.write


# ---------------------------------------------------------------- sheets


def eligible(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Posts that can be annotated: one image reference and a non-empty caption."""
    has_image = df["image_url"].notna() & (df["image_url"].astype(str).str.strip() != "")
    has_caption = df["caption"].notna() & (df["caption"].astype(str).str.strip() != "")
    keep = has_image & has_caption
    return df[keep], {
        "posts": len(df),
        "eligible": int(keep.sum()),
        "excluded_no_image": int((~has_image).sum()),
        "excluded_no_caption": int((has_image & ~has_caption).sum()),
        "excluded_ids": sorted(df.loc[~keep, "item_id"].astype(str))[:50],
    }


def sheet_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Blank v2 rows for manifest posts (no labels, attributes or scores)."""
    sha = df["image_sha256"] if "image_sha256" in df else pd.Series(None, index=df.index)
    out = pd.DataFrame(
        {
            "dataset_id": df["dataset"].astype(str),
            "post_id": df["item_id"].astype(str),
            "profile_id": df["group_id"].astype(str),
            "image_id": [
                schema.image_id(None if pd.isna(s) else str(s), str(u))
                for s, u in zip(sha, df["image_url"], strict=True)
            ],
            "caption_id": [schema.caption_id(str(c)) for c in df["caption"]],
            "image": df["image_url"].astype(str),
            "caption": df["caption"].astype(str),
        }
    )
    return schema.blank(out)


def make_sheet(manifest_paths: Sequence[str | Path], seed: int = SEED) -> tuple[pd.DataFrame, dict]:
    """Blank sheet for annotator A: eligible post-level items only, shuffled."""
    df = pd.concat([manifest.read(p) for p in manifest_paths], ignore_index=True)
    if df["item_id"].duplicated().any():
        dup = sorted(df.loc[df["item_id"].duplicated(), "item_id"])[:5]
        raise ValueError(f"duplicate post ids in the manifests: {dup}")
    ok, report = eligible(df)
    sheet = sheet_rows(ok).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return sheet, report


def pilot_sheets(sheet: pd.DataFrame, n: int = 40, seed: int = SEED) -> dict[str, pd.DataFrame]:
    """Blank pilot sheets (D-092): the same `n` random posts for A, B and A's retest, each in
    its own order so the retest is not a copy of the first pass. Labels are always blank."""
    if not 0 < n <= len(sheet):
        raise ValueError(f"pilot size {n} must be between 1 and {len(sheet)}")
    base = schema.blank(sheet.sample(n=n, random_state=seed + 100))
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
    """Blank sheet for annotator B: up to `per_category` posts A marked present for every
    category (rare ones first), then random posts up to n. Never includes A's labels, and
    never a post in `exclude` (the pilot posts B has already seen)."""
    rng = random.Random(seed)
    sheet_a = sheet_a[~sheet_a["post_id"].isin(set(exclude))]
    by_cat: dict[str, list[str]] = {}
    for _, r in sheet_a.iterrows():
        for c in schema.positives(r):
            by_cat.setdefault(c, []).append(r["post_id"])
    chosen: list[str] = []
    for cat in sorted(by_cat, key=lambda c: (len(by_cat[c]), c)):
        pool = sorted(set(by_cat[cat]) - set(chosen))
        rng.shuffle(pool)
        chosen += pool[:per_category]
    rest = sorted(set(sheet_a["post_id"]) - set(chosen))
    rng.shuffle(rest)
    chosen += rest[: max(0, n - len(chosen))]
    b = schema.blank(sheet_a[sheet_a["post_id"].isin(chosen)])
    return b.sample(frac=1.0, random_state=seed + 1).reset_index(drop=True)


def retest_sheet(sheet_a: pd.DataFrame, n: int = 20, seed: int = SEED) -> pd.DataFrame:
    """Drift check (D-118): a blank sheet of the `n` posts A labelled first (earliest
    timestamps), shuffled, for A to label again at the very end. Agreement of the two passes
    (`agreement --retest`) shows whether A's reading of the guide moved over the sessions."""
    done = sheet_a[[schema.is_done(r) for _, r in sheet_a.iterrows()]]
    if len(done) < n:
        raise ValueError(f"A has finished {len(done)} posts; a retest of {n} needs more")
    first = done.sort_values(["annotation_timestamp", "post_id"], kind="stable").head(n)
    return schema.blank(first).sample(frac=1.0, random_state=seed + 7).reset_index(drop=True)


def keep_reasons(conf: pd.DataFrame, path: str | Path) -> pd.DataFrame:
    """Rerunning `conflicts` keeps the reason codes and notes already written for the same
    (post, category, a, b); a conflict that changed starts blank again."""
    if not Path(path).exists():
        return conf
    old = pd.read_csv(path, dtype=str, keep_default_na=False)
    if "reason" not in old.columns:
        return conf
    k = ["post_id", "category", "a", "b"]
    prev = {tuple(r[c] for c in k): (r["reason"], r.get("note", "")) for _, r in old.iterrows()}
    conf = conf.copy()
    for i, r in conf.iterrows():
        if (hit := prev.get(tuple(r[c] for c in k))) is not None:
            conf.loc[i, ["reason", "note"]] = list(hit)
    return conf


def conflict_reasons(conf: pd.DataFrame) -> dict:
    """Counts of the adjudication reason codes per category; blank = not coded yet."""
    if "reason" not in conf.columns:
        conf = conf.assign(reason="")
    bad = sorted({r for r in conf["reason"] if r and r not in REASONS})
    if bad:
        raise ValueError(f"unknown reason codes {bad}; use one of {list(REASONS)}")
    out: dict = {"codes": list(REASONS), "conflicts": len(conf), "categories": {}}
    for c in CATEGORIES:
        part = conf[conf["category"] == c.id]
        out["categories"][c.id] = {
            "name": c.name,
            "conflicts": len(part),
            **{r: int((part["reason"] == r).sum()) for r in REASONS},
            "not_coded": int((part["reason"] == "").sum()),
        }
    out["not_coded"] = int((conf["reason"] == "").sum())
    return out


# ---------------------------------------------------------------- validation


def validate(sheet: pd.DataFrame, allow_incomplete: bool = False) -> dict:
    """Check one annotator's sheet. Problems are listed, never fixed or dropped."""
    problems: list[str] = []
    warnings: list[str] = []
    for _, r in sheet.iterrows():
        problems += [f"{r['post_id']}: {p}" for p in schema.row_problems(r, allow_incomplete)]
    key = sheet["post_id"] + "\t" + sheet["annotator_id"]
    for k in sorted(set(key[key.duplicated()])):
        problems.append(f"{k.split(chr(9))[0]}: duplicate annotation record")
    annotators = sorted({a for a in sheet["annotator_id"] if a.strip()})
    if len(annotators) > 1:
        problems.append(f"one sheet must hold one annotator, found {annotators}")
    for col in ("image_id", "caption_id"):
        dup = sheet.loc[sheet[col].duplicated(keep=False) & (sheet[col] != ""), col]
        if len(dup):
            warnings.append(
                f"{dup.nunique()} {col}s appear in more than one post (same image/caption "
                "twice): check pairing and near-duplicate leakage"
            )
    done = sheet[[schema.is_done(r) for _, r in sheet.iterrows()]]
    counts = {
        c.id: {
            "name": c.name,
            "present": int((done[c.column] == schema.PRESENT).sum()),
            "absent": int((done[c.column] == schema.ABSENT).sum()),
            "not_assessable": int((done[c.column] == schema.NOT_ASSESSABLE).sum()),
        }
        for c in CATEGORIES
    }
    return {
        "schema_version": schema.SCHEMA_VERSION,
        "posts": len(sheet),
        "annotated": len(done),
        "annotators": annotators,
        "posts_with_a_present_category": int(
            sum(bool(schema.positives(r)) for _, r in done.iterrows())
        ),
        "categories": counts,
        "severity": dict(Counter(done["severity"])),
        "evidence_source": dict(Counter(done["evidence_source"])),
        "image_caption_disagreement": int((done["image_caption_disagreement"] == "1").sum()),
        "uncertain": int((done["uncertainty_flag"] == "1").sum()),
        "problems": problems,
        "warnings": warnings,
    }


# ---------------------------------------------------------------- conflicts and reference


def _by_post(df: pd.DataFrame) -> dict[str, pd.Series]:
    return {r["post_id"]: r for _, r in df.iterrows()}


def check_independent(a: pd.DataFrame, b: pd.DataFrame, retest: bool = False) -> None:
    """Agreement and conflicts use two independent raw files, never adjudicated ones."""
    ida = set(a["annotator_id"]) - {""}
    idb = set(b["annotator_id"]) - {""}
    if (ida | idb) & NOT_INDEPENDENT:
        raise ValueError("agreement needs the raw A and B files, not adjudicated/reference ones")
    if ida & idb and not retest:
        raise ValueError(f"both files are by {sorted(ida & idb)}; use --retest for A vs A")


def conflicts(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """Every (post, category) where A and B differ, null included, on posts both finished."""
    ra, rb = _by_post(a), _by_post(b)
    rows = []
    for pid in sorted(set(ra) & set(rb)):
        if not (schema.is_done(ra[pid]) and schema.is_done(rb[pid])):
            continue
        for c in CATEGORIES:
            va, vb = ra[pid][c.column], rb[pid][c.column]
            if va != vb:
                row = {"post_id": pid, "category": c.id, "name": c.name, "a": va, "b": vb}
                rows.append({**row, "reason": "", "note": ""})
    return pd.DataFrame(rows, columns=["post_id", "category", "name", "a", "b", "reason", "note"])


def adjudication_sheet(a: pd.DataFrame, conf: pd.DataFrame) -> pd.DataFrame:
    """Blank adjudication rows (annotator_id 'adjudicated') for every post with a conflict."""
    rows = a[a["post_id"].isin(set(conf["post_id"]))]
    out = schema.blank(rows)
    out["annotator_id"] = "adjudicated"
    return out.reset_index(drop=True)


def reference(
    a: pd.DataFrame, b: pd.DataFrame, adjudication: pd.DataFrame | None
) -> tuple[pd.DataFrame, dict]:
    """Reference labels: A's rows, replaced by the adjudicated row wherever A and B differ.
    Every conflict must be adjudicated; 'null' is kept as 'null', never turned into '0'."""
    conf = conflicts(a, b)
    adj = {} if adjudication is None else _by_post(adjudication)
    missing = sorted(set(conf["post_id"]) - set(adj))
    if missing:
        raise ValueError(f"{len(missing)} conflicting posts not adjudicated, e.g. {missing[:5]}")
    for pid, r in adj.items():
        if probs := schema.row_problems(r):
            raise ValueError(f"adjudication row {pid} invalid: {probs[:3]}")
    ref = a.copy().set_index("post_id")
    for pid, r in adj.items():
        if pid not in ref.index:
            raise ValueError(f"adjudicated post {pid} is not in A's sheet")
        for col in schema.ANSWER_COLUMNS:
            ref.loc[pid, col] = r[col]
    ref["annotator_id"] = "reference"
    ref = ref.reset_index()[list(schema.COLUMNS)]
    return ref, {
        "posts": len(ref),
        "double_annotated": len(set(a["post_id"]) & set(b["post_id"])),
        "conflicting_labels": len(conf),
        "conflicting_posts": int(conf["post_id"].nunique()) if len(conf) else 0,
        "adjudicated_posts": len(adj),
        "not_assessable_labels": int(
            sum((ref[c.column] == schema.NOT_ASSESSABLE).sum() for c in CATEGORIES)
        ),
    }


def _ids(path: str) -> list[str]:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return list(df["post_id"])


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("manifests", nargs="+")
    s.add_argument("out")
    s.add_argument("--report", default=None, help="write the eligibility report here (JSON)")
    v = sub.add_parser("validate")
    v.add_argument("sheet")
    v.add_argument("--allow-incomplete", action="store_true", help="report progress mid-way")
    v.add_argument("--out", default=None)
    m = sub.add_parser("sample")
    m.add_argument("sheet_a")
    m.add_argument("out")
    m.add_argument("--n", type=int, default=200)
    m.add_argument("--per-category", type=int, default=10)
    m.add_argument("--exclude", action="append", default=[], help="CSV with post_id to skip")
    pl = sub.add_parser("pilot")
    pl.add_argument("sheet")
    pl.add_argument("out_dir")
    pl.add_argument("--n", type=int, default=40)
    c = sub.add_parser("conflicts")
    for x in ("a", "b", "out", "adjudication_out"):
        c.add_argument(x)
    c.add_argument("--retest", action="store_true")
    r = sub.add_parser("reference")
    for x in ("a", "b", "adjudication", "out"):
        r.add_argument(x)
    rt = sub.add_parser("retest", help="drift check: A's first n posts again, blank (D-118)")
    rt.add_argument("sheet_a")
    rt.add_argument("out")
    rt.add_argument("--n", type=int, default=20)
    rs = sub.add_parser("reasons", help="count adjudication reason codes (D-118)")
    rs.add_argument("conflicts")
    rs.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "sheet":
        sheet, rep = make_sheet(a.manifests)
        write_sheet(sheet, a.out)
        if a.report:
            Path(a.report).parent.mkdir(parents=True, exist_ok=True)
            Path(a.report).write_text(json.dumps(rep, indent=2) + "\n")
        print(f"wrote {a.out}: {len(sheet)} eligible posts ({rep['posts']} in the manifests)")
    elif a.cmd == "validate":
        res = validate(read_sheet(a.sheet), a.allow_incomplete)
        text = json.dumps(res, indent=2, ensure_ascii=False)
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(text + "\n")
        print(text)
        raise SystemExit(1 if res["problems"] else 0)
    elif a.cmd == "sample":
        skip = [i for x in a.exclude for i in _ids(x)]
        b = stratified_sample(read_sheet(a.sheet_a), a.n, a.per_category, exclude=skip)
        write_sheet(b, a.out)
        print(f"wrote {a.out}: {len(b)} posts for annotator B (blind, {len(set(skip))} excluded)")
    elif a.cmd == "pilot":
        copies = pilot_sheets(read_sheet(a.sheet), a.n)
        out = Path(a.out_dir)
        for name, df in copies.items():
            write_sheet(df, out / f"{name}_blank.csv")
        ids = copies["pilot_a"][["post_id", "profile_id", "image_id", "caption_id"]]
        ids.sort_values("post_id").to_csv(out / "pilot_ids.csv", index=False, lineterminator="\n")
        print(f"wrote {out}: {a.n} pilot posts x {len(PILOT_COPIES)} copies + pilot_ids.csv")
    elif a.cmd == "conflicts":
        sa, sb = read_sheet(a.a), read_sheet(a.b)
        check_independent(sa, sb, a.retest)
        conf = keep_reasons(conflicts(sa, sb), a.out)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        conf.to_csv(a.out, index=False, lineterminator="\n")
        write_sheet(adjudication_sheet(sa, conf), a.adjudication_out)
        print(f"{len(conf)} conflicting labels on {conf['post_id'].nunique()} posts → {a.out}")
    elif a.cmd == "retest":
        rt = retest_sheet(read_sheet(a.sheet_a), a.n)
        write_sheet(rt, a.out)
        print(f"wrote {a.out}: {len(rt)} of A's first posts, blank, for the drift check")
    elif a.cmd == "reasons":
        res = conflict_reasons(pd.read_csv(a.conflicts, dtype=str, keep_default_na=False))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
        print(json.dumps(res, indent=2))
    else:
        adj = read_sheet(a.adjudication) if Path(a.adjudication).exists() else None
        ref, rep = reference(read_sheet(a.a), read_sheet(a.b), adj)
        write_sheet(ref, a.out)
        print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
