"""Prevalence and power check from the pilot sheets, before splits-v1 is frozen (D-020, D-102).

The pilot (D-092) gives the first estimate of how often each category occurs in PRISM posts.
This projects how many positives each split will hold and flags categories that would have
fewer than 20 validation positives (D-020): thresholds chosen on so few positives are
unstable, and the confidence interval of a recall is wide. A flag is a reason to revisit the
split (e.g. a label-stratified group split) or the category **before** freezing, never after
the test split is used.

Planning estimate only, not a thesis result: the pilot is small (≈40 posts) and read before
adjudication. A "null" (not assessable) is left out of the denominator, never counted as a
negative (D-097). Each annotator's sheet is estimated on its own; the projection uses the
lower of the two point estimates (conservative) and the lower Wilson bound as a pessimistic
case.

Run: uv run python -m ppc.labels.power data/annotations/pilot/pilot_a.csv
         data/annotations/pilot/pilot_b.csv --manifest data/manifests/prism_raw.parquet
         --out results/p1/power.json
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
from pathlib import Path

import yaml

from ppc import runtime
from ppc.labels import schema
from ppc.labels.schema import CATEGORIES

MIN_VAL_POSITIVES = 20  # D-020
Z95 = 1.959964
ASSUMED_RECALL = 0.8  # for the CI-width illustration only


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float] | None:
    """Wilson score interval for k successes in n trials; None when n == 0."""
    if n <= 0:
        return None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def recall_halfwidth(n_pos: float, recall: float = ASSUMED_RECALL) -> float | None:
    """Half-width of the 95% Wilson CI of a recall measured on `n_pos` positives."""
    n = math.floor(n_pos)
    if n < 1:
        return None
    lo, hi = wilson(round(recall * n), n)
    return round((hi - lo) / 2, 4)


def prevalence(sheet) -> dict:
    """Per category: positives / assessable posts on finished rows; null is not a negative."""
    done = [r for _, r in sheet.iterrows() if schema.is_done(r)]
    out = {"n_done": len(done), "categories": {}}
    for c in CATEGORIES:
        vals = [str(r[c.column]) for r in done]
        k, n = vals.count(schema.PRESENT), sum(v in (schema.PRESENT, schema.ABSENT) for v in vals)
        ci = wilson(k, n)
        out["categories"][c.id] = {
            "positives": k,
            "assessable": n,
            "null": vals.count(schema.NOT_ASSESSABLE),
            "prevalence": round(k / n, 4) if n else None,
            "ci95": [round(ci[0], 4), round(ci[1], 4)] if ci else None,
        }
    return out


def split_sizes(n_posts: int, ratios: Sequence[float]) -> dict[str, int]:
    names = ("train", "val", "test")
    return {s: round(n_posts * r) for s, r in zip(names, ratios, strict=True)}


def project(sheets: dict[str, dict], sizes: dict[str, int], tiers: dict[str, str]) -> dict:
    out: dict = {}
    for c in CATEGORIES:
        est = [s["categories"][c.id] for s in sheets.values()]
        est = [e for e in est if e["prevalence"] is not None]
        tier = tiers.get(c.name)
        if not est:
            out[c.id] = {"name": c.name, "tier": tier, "available": False}
            continue
        low = min(est, key=lambda e: e["prevalence"])
        p, p_lo = low["prevalence"], low["ci95"][0]
        expected = {s: round(p * n, 1) for s, n in sizes.items()}
        pessimistic = {s: round(p_lo * n, 1) for s, n in sizes.items()}
        out[c.id] = {
            "name": c.name,
            "tier": tier,
            "available": True,
            "planning_prevalence": p,
            "planning_prevalence_low": p_lo,
            "expected_positives": expected,
            "pessimistic_positives": pessimistic,
            "recall_ci_halfwidth_val": recall_halfwidth(expected["val"]),
            "below_min_val_positives": expected["val"] < MIN_VAL_POSITIVES,
            "pessimistic_below_min": pessimistic["val"] < MIN_VAL_POSITIVES,
        }
    return out


def run(
    sheets: dict[str, object],
    n_posts: int,
    ratios: Sequence[float],
    tiers: dict[str, str] | None = None,
) -> dict:
    tiers = tiers or {}
    prev = {name: prevalence(df) for name, df in sheets.items()}
    sizes = split_sizes(n_posts, ratios)
    proj = project(prev, sizes, tiers)
    flagged = [cid for cid, v in proj.items() if v.get("below_min_val_positives")]
    return {
        "provenance": runtime.provenance(),
        "basis": "pilot sheets before adjudication; planning estimate, not a thesis result",
        "schema_version": schema.SCHEMA_VERSION,
        "min_val_positives": MIN_VAL_POSITIVES,
        "assumed_recall_for_ci": ASSUMED_RECALL,
        "n_posts": n_posts,
        "ratios": list(ratios),
        "split_sizes": sizes,
        "sheets": prev,
        "projection": proj,
        "flagged": flagged,
        "flagged_high_risk": [c for c in flagged if proj[c].get("tier") == "high"],
    }


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sheets", nargs="+", help="raw pilot sheets (A, B), schema post-labels-v2")
    ap.add_argument("--manifest", help="posts manifest; its row count is the number of posts")
    ap.add_argument("--n-posts", type=int, help="number of posts, instead of --manifest")
    ap.add_argument("--splits", default="configs/data/splits.yaml")
    ap.add_argument("--tiers", default="data/label_mapping.csv")
    ap.add_argument("--out", default="results/p1/power.json")
    a = ap.parse_args(argv)
    if (a.manifest is None) == (a.n_posts is None):
        ap.error("give exactly one of --manifest or --n-posts")
    if a.manifest:
        import pandas as pd

        n_posts = len(pd.read_parquet(a.manifest, columns=["item_id"]))
    else:
        n_posts = a.n_posts
    ratios = yaml.safe_load(Path(a.splits).read_text())["ratios"]
    tiers: dict[str, str] = {}
    if Path(a.tiers).exists():
        from ppc.labels.mapping import MappingTable

        tiers = MappingTable.load(a.tiers).tiers
    sheets = {Path(p).stem: schema.read(p) for p in a.sheets}
    res = run(sheets, n_posts, ratios, tiers)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    for cid, v in res["projection"].items():
        if not v["available"]:
            print(f"{cid} {v['name']:35s} no assessable pilot posts")
            continue
        flag = "  < 20 val positives (D-020)" if v["below_min_val_positives"] else ""
        print(
            f"{cid} {v['name']:35s} p={v['planning_prevalence']:.3f} "
            f"val≈{v['expected_positives']['val']:.0f}{flag}"
        )


if __name__ == "__main__":
    main()
