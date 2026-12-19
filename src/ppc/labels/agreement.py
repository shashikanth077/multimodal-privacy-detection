"""Inter-annotator agreement on the post-level subset: Cohen's kappa per category, with
Krippendorff's alpha (nominal) reported next to it (D-094a). Kappa on the >= 200-post blind
sample stays the gate (D-016); alpha is reported, not gated.

Input: two CSV files with columns `item_id,labels` where labels are ';'-separated target
categories ('' = none). Only items labelled by both annotators count.

Run: uv run python -m ppc.labels.agreement ann_a.csv ann_b.csv results/p1/agreement.json
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Iterable, Sequence
from pathlib import Path


def cohen_kappa(a: Sequence[bool], b: Sequence[bool]) -> float | None:
    """Cohen's kappa for two binary ratings. None when chance agreement is 1 (undefined)."""
    if len(a) != len(b) or not a:
        raise ValueError("ratings must be non-empty and of equal length")
    n = len(a)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    if pe >= 1.0:
        return None
    return (po - pe) / (1 - pe)


def krippendorff_alpha(units: Sequence[Sequence[object | None]]) -> float | None:
    """Krippendorff's alpha, nominal metric, any number of coders, missing values allowed.

    `units` = one list of ratings per item (None = not rated). Items with fewer than two
    ratings are not pairable and are ignored. None when there is no variation at all
    (expected disagreement 0, alpha undefined) or no pairable item.
    """
    from collections import Counter

    coincid: Counter = Counter()  # o_ck
    for unit in units:
        vals = [v for v in unit if v is not None]
        m = len(vals)
        if m < 2:
            continue
        for i, c in enumerate(vals):
            for j, k in enumerate(vals):
                if i != j:
                    coincid[(c, k)] += 1.0 / (m - 1)
    n = sum(coincid.values())
    if n == 0:
        return None
    marg: Counter = Counter()
    for (c, _k), v in coincid.items():
        marg[c] += v
    d_obs = sum(v for (c, k), v in coincid.items() if c != k) / n
    d_exp = sum(marg[c] * marg[k] for c in marg for k in marg if c != k) / (n * (n - 1))
    if d_exp == 0:
        return None
    return 1.0 - d_obs / d_exp


def read_annotations(path: str | Path) -> dict[str, set[str]]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        return {
            row["item_id"]: {c.strip() for c in row["labels"].split(";") if c.strip()}
            for row in csv.DictReader(f)
        }


def per_category(
    ann_a: dict[str, set[str]], ann_b: dict[str, set[str]], categories: Iterable[str] = ()
) -> dict:
    items = sorted(set(ann_a) & set(ann_b))
    cats = sorted(set(categories) | set().union(*ann_a.values(), *ann_b.values()))
    out: dict = {"n_items": len(items), "categories": {}}
    for c in cats:
        a = [c in ann_a[i] for i in items]
        b = [c in ann_b[i] for i in items]
        k = cohen_kappa(a, b) if items else None
        al = krippendorff_alpha(list(zip(a, b, strict=True))) if items else None
        out["categories"][c] = {
            "kappa": None if k is None else round(k, 4),
            "alpha": None if al is None else round(al, 4),
            "positives_a": sum(a),
            "positives_b": sum(b),
            "percent_agreement": round(
                sum(x == y for x, y in zip(a, b, strict=True)) / len(items), 4
            )
            if items
            else None,
        }
    ks = [v["kappa"] for v in out["categories"].values() if v["kappa"] is not None]
    out["mean_kappa"] = round(sum(ks) / len(ks), 4) if ks else None
    als = [v["alpha"] for v in out["categories"].values() if v["alpha"] is not None]
    out["mean_alpha"] = round(sum(als) / len(als), 4) if als else None
    out["gate_statistic"] = "kappa (D-016); alpha reported alongside (D-094)"
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ann_a")
    ap.add_argument("ann_b")
    ap.add_argument("out_json")
    a = ap.parse_args(argv)
    res = per_category(read_annotations(a.ann_a), read_annotations(a.ann_b))
    Path(a.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out_json).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
