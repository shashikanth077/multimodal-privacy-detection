"""Independent human publication-action labels — the RQ3 reference (D-094b).

Annotators look at the post (image + caption) and choose what a careful platform should do:
`no_warning`, `specific_warning` or `request_review`, with a short reason. They see NO model
score, category prediction or policy output, and the sheet shows no split. The policy layer
is then judged against these actions, so the reference is not derived from the policy.

  python -m ppc.labels.actions sheet <manifest> data/annotations/actions/actions_a_blank.csv
  python -m ppc.labels.actions validate <filled.csv>
  python -m ppc.labels.actions agreement a.csv b.csv results/p1/action_agreement.json
  python -m ppc.labels.actions conflicts a.csv b.csv data/annotations/actions/conflicts.csv
  python -m ppc.labels.actions reference a.csv b.csv <adjudicated.csv> <out reference.csv>

`ppc.models.predict` joins reference.csv (config `action_reference`) as `expected_action`.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from ppc.data import manifest
from ppc.labels.agreement import krippendorff_alpha

ACTIONS = ("no_warning", "specific_warning", "request_review")  # thesis vocabulary (D-071)
SHEET_COLUMNS = (
    "item_id", "image_url", "caption", "annotator_id", "action", "reason", "annotation_timestamp",
)  # fmt: skip
SCHEMA_VERSION = "actions-v2"  # adds annotator_id and annotation_timestamp (D-096)


class ActionSheetError(ValueError):
    pass


def sheet(
    manifest_path: str | Path,
    out: str | Path,
    seed: int = 20261130,
    only: str | Path | None = None,
) -> int:
    """Blank sheet, seeded random order, no split / labels / scores shown. `only` = a CSV
    with an `item_id` column (e.g. annotator B's blind sample) to restrict the posts."""
    df = manifest.read(manifest_path)
    if only is not None:
        with Path(only).open(newline="", encoding="utf-8") as f:
            keep = {r.get("post_id") or r["item_id"] for r in csv.DictReader(f)}
        df = df[df["item_id"].isin(keep)].reset_index(drop=True)
    order = np.random.default_rng(seed).permutation(len(df))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(SHEET_COLUMNS)
        for i in order:
            r = df.iloc[i]
            w.writerow([r["item_id"], r["image_url"] or "", r["caption"] or "", "", "", "", ""])
    return len(df)


def read(path: str | Path, require_complete: bool = True) -> dict[str, dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out: dict[str, dict[str, str]] = {}
    errors = []
    for n, r in enumerate(rows, start=2):
        a = (r.get("action") or "").strip()
        reason = (r.get("reason") or "").strip()
        if r["item_id"] in out:
            errors.append(f"line {n}: duplicate item {r['item_id']}")
        if not a:
            if require_complete:
                errors.append(f"line {n}: {r['item_id']} has no action")
            continue
        if a not in ACTIONS:
            errors.append(f"line {n}: action {a!r} is not one of {ACTIONS}")
        if a != "no_warning" and not reason:
            errors.append(f"line {n}: {r['item_id']} needs a reason for {a}")
        if "annotator_id" in r and not (r.get("annotator_id") or "").strip():
            errors.append(f"line {n}: {r['item_id']} has no annotator_id")
        out[r["item_id"]] = {"action": a, "reason": reason}
    if errors:
        raise ActionSheetError("; ".join(errors[:20]))
    return out


def cohen_kappa_multi(a: Sequence[str], b: Sequence[str]) -> float | None:
    n = len(a)
    if n == 0 or n != len(b):
        raise ValueError("ratings must be non-empty and of equal length")
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in ACTIONS)
    return None if pe >= 1.0 else (po - pe) / (1 - pe)


def agreement(ann_a: dict, ann_b: dict) -> dict:
    items = sorted(set(ann_a) & set(ann_b))
    a = [ann_a[i]["action"] for i in items]
    b = [ann_b[i]["action"] for i in items]
    table = {x: {y: 0 for y in ACTIONS} for x in ACTIONS}
    for x, y in zip(a, b, strict=True):
        table[x][y] += 1
    k = cohen_kappa_multi(a, b) if items else None
    al = krippendorff_alpha(list(zip(a, b, strict=True))) if items else None
    return {
        "n_items": len(items),
        "kappa": None if k is None else round(k, 4),
        "alpha": None if al is None else round(al, 4),
        "percent_agreement": round(sum(x == y for x, y in zip(a, b, strict=True)) / len(items), 4)
        if items
        else None,
        "table_a_by_b": table,
        "note": "reported before adjudication (D-094b)",
    }


def conflicts(ann_a: dict, ann_b: dict, out: str | Path) -> int:
    items = sorted(i for i in set(ann_a) & set(ann_b) if ann_a[i]["action"] != ann_b[i]["action"])
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["item_id", "action_a", "reason_a", "action_b", "reason_b", "action", "reason"])
        for i in items:
            w.writerow(
                [
                    i,
                    ann_a[i]["action"],
                    ann_a[i]["reason"],
                    ann_b[i]["action"],
                    ann_b[i]["reason"],
                    "",
                    "",
                ]
            )
    return len(items)


def reference(ann_a: dict, ann_b: dict, adjudicated: dict, out: str | Path) -> dict:
    """Final action per post: the agreed action, or the adjudicated one. Unresolved = error."""
    rows, open_items = [], []
    for i in sorted(set(ann_a) | set(ann_b)):
        a, b = ann_a.get(i), ann_b.get(i)
        if a and b and a["action"] == b["action"]:
            rows.append((i, a["action"], "agreed"))
        elif i in adjudicated:
            rows.append((i, adjudicated[i]["action"], "adjudicated"))
        elif (a is None) != (b is None):  # B labels only the agreement sample
            rows.append((i, (a or b)["action"], "single_annotator"))
        else:
            open_items.append(i)
    if open_items:
        raise ActionSheetError(f"{len(open_items)} disagreements not adjudicated: {open_items[:5]}")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["item_id", "expected_action", "basis"])
        w.writerows(rows)
    basis = {k: sum(r[2] == k for r in rows) for k in ("agreed", "adjudicated", "single_annotator")}
    return {"n": len(rows), "basis": basis}


def load_reference(path: str | Path) -> dict[str, str]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        ref = {r["item_id"]: r["expected_action"] for r in csv.DictReader(f)}
    bad = sorted({a for a in ref.values() if a not in ACTIONS})
    if bad:
        raise ActionSheetError(f"unknown actions in {path}: {bad}")
    return ref


def load_basis(path: str | Path) -> dict[str, str]:
    """How each reference action was decided: agreed / adjudicated / single_annotator."""
    with Path(path).open(newline="", encoding="utf-8") as f:
        return {r["item_id"]: r.get("basis") or "unknown" for r in csv.DictReader(f)}


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("manifest")
    s.add_argument("out")
    s.add_argument("--seed", type=int, default=20261130)
    s.add_argument("--only", help="CSV with item_id column: restrict to these posts")
    v = sub.add_parser("validate")
    v.add_argument("csv")
    for name in ("agreement", "conflicts"):
        p = sub.add_parser(name)
        p.add_argument("a")
        p.add_argument("b")
        p.add_argument("out")
    r = sub.add_parser("reference")
    r.add_argument("a")
    r.add_argument("b")
    r.add_argument("adjudicated")
    r.add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "sheet":
        print(f"{sheet(a.manifest, a.out, a.seed, a.only)} posts → {a.out}")
    elif a.cmd == "validate":
        print(f"{len(read(a.csv))} actions OK")
    elif a.cmd == "agreement":
        res = agreement(read(a.a), read(a.b))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
        print(json.dumps(res, indent=2))
    elif a.cmd == "conflicts":
        print(f"{conflicts(read(a.a), read(a.b), a.out)} disagreements → {a.out}")
    else:
        adj = read(a.adjudicated) if Path(a.adjudicated).exists() else {}
        print(reference(read(a.a), read(a.b), adj, a.out))


if __name__ == "__main__":
    main()
