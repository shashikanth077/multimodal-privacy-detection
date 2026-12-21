"""Inter-annotator agreement on the post-level subset, per category (D-016, D-094a, D-096).

Cohen's kappa per category on the posts both annotators finished, with Krippendorff's alpha
(nominal) reported next to it. Kappa on the >= 200-post blind sample is the gate (D-016;
kappa >= 0.60); alpha is reported, not gated. Values are "1" / "0" / "null": a "null" (not
assessable) is a missing value, never a "0" -- kappa uses the posts where both gave 1 or 0,
alpha treats null as not rated. Inputs are the two raw, independent sheets (schema
post-labels-v2); adjudicated or reference files are refused, so agreement is always
measured before adjudication.

Run: uv run python -m ppc.labels.agreement a.csv b.csv results/p1/agreement.json
     (pilot retest, A vs A: add --retest; reported as self-consistency, D-092)
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from ppc.labels import schema
from ppc.labels.schema import CATEGORIES

KAPPA_GATE = 0.60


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


def read_annotations(path: str | Path) -> pd.DataFrame:
    return schema.read(path)


def per_category(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    """Agreement per category on posts both annotators finished (pre-adjudication)."""
    ra = {r["post_id"]: r for _, r in a.iterrows() if schema.is_done(r)}
    rb = {r["post_id"]: r for _, r in b.iterrows() if schema.is_done(r)}
    items = sorted(set(ra) & set(rb))
    out: dict = {
        "schema_version": schema.SCHEMA_VERSION,
        "stage": "pre-adjudication",
        "n_items": len(items),
        "categories": {},
    }
    for c in CATEGORIES:
        va = [ra[i][c.column] for i in items]
        vb = [rb[i][c.column] for i in items]
        both = [(x, y) for x, y in zip(va, vb, strict=True) if "null" not in (x, y)]
        xa = [x == "1" for x, _ in both]
        xb = [y == "1" for _, y in both]
        k = cohen_kappa(xa, xb) if both else None
        units = [
            [None if x == "null" else x, None if y == "null" else y]
            for x, y in zip(va, vb, strict=True)
        ]
        al = krippendorff_alpha(units) if items else None
        out["categories"][c.id] = {
            "name": c.name,
            "n_both_assessable": len(both),
            "kappa": None if k is None else round(k, 4),
            "alpha": None if al is None else round(al, 4),
            "positives_a": sum(xa),
            "positives_b": sum(xb),
            "null_a": va.count("null"),
            "null_b": vb.count("null"),
            "percent_agreement": round(sum(x == y for x, y in both) / len(both), 4)
            if both
            else None,
            "meets_gate": None if k is None else k >= KAPPA_GATE,
        }
    ks = [v["kappa"] for v in out["categories"].values() if v["kappa"] is not None]
    out["mean_kappa"] = round(sum(ks) / len(ks), 4) if ks else None
    als = [v["alpha"] for v in out["categories"].values() if v["alpha"] is not None]
    out["mean_alpha"] = round(sum(als) / len(als), 4) if als else None
    out["gate_statistic"] = f"kappa >= {KAPPA_GATE} per category (D-016); alpha reported (D-094)"
    out["below_gate"] = [cid for cid, v in out["categories"].items() if v["meets_gate"] is False]
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ann_a")
    ap.add_argument("ann_b")
    ap.add_argument("out_json")
    ap.add_argument("--retest", action="store_true", help="A vs A (self-consistency, D-092)")
    a = ap.parse_args(argv)
    from ppc.labels.annotate import check_independent

    sa, sb = read_annotations(a.ann_a), read_annotations(a.ann_b)
    check_independent(sa, sb, a.retest)
    res = per_category(sa, sb)
    res["comparison"] = "self-consistency (retest)" if a.retest else "two independent annotators"
    Path(a.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out_json).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
