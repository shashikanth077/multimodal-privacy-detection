"""Synthetic policy-evaluation scenarios with independently reviewed actions (D-094c).

About 100 researcher-authored posts that test the policy layer where real posts are thin:
every category, image-only, caption-only, cross-modal and image-caption disagreement cases,
clear and borderline variants, plus harmless posts. The author writes the post and an
expected action; a second person reviews the action on an own sheet that shows neither the
policy output nor the author's action (`review-sheet`, then `merge-review`); disagreements
are adjudicated. Test-scenario actions are written to the reference only after policy-v1.0.
Scenario results are always reported apart from PRISM and FineViP (rule 7) and called
"controlled scenarios", never real posts.

  python -m ppc.policy.scenarios plan data/scenarios/scenarios.csv          # blank coverage plan
  python -m ppc.policy.scenarios review-sheet data/scenarios/scenarios.csv <review.csv>
  python -m ppc.policy.scenarios merge-review data/scenarios/scenarios.csv <review.csv>
  python -m ppc.policy.scenarios check data/scenarios/scenarios.csv \
      --out results/p1/scenarios_check.json
  python -m ppc.policy.scenarios build data/scenarios/scenarios.csv \
      data/manifests/scenarios.parquet data/scenarios/reference.csv
The scenario manifest stays separate from the training manifest: `ppc.models.predict` scores
it with the frozen models (config `score_also`), so scenarios never train, calibrate or tune.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from ppc.data import manifest
from ppc.labels.actions import ACTIONS

EVIDENCE = ("image_only", "caption_only", "cross_modal", "disagreement")
VARIANTS = ("clear", "borderline")
N_HARMLESS = 12
VAL_SHARE = 0.2  # rehearsal share; the rest is test (locked until policy-v1.0)
COLUMNS = (
    "scenario_id", "category", "evidence", "variant", "split",
    "image_description", "image_file", "caption", "labels",
    "action_author", "reason_author", "action_reviewer", "reason_reviewer",
    "action_final", "note",
)  # fmt: skip


def plan(
    categories: Sequence[str],
    seed: int = 20261130,
    per_cell: int = 1,
    n_harmless: int = N_HARMLESS,
) -> list[dict]:
    """Coverage plan: every category x evidence type x variant, `per_cell` times, plus
    harmless posts. 11 categories (D-006): 1 x 88 + 12 = 100; 5 categories (D-096):
    2 x 40 + 20 = 100."""
    cells = [
        (c, e, v) for c in categories for e in EVIDENCE for v in VARIANTS for _ in range(per_cell)
    ]
    cells += [("", "harmless", VARIANTS[i % 2]) for i in range(n_harmless)]
    rng = np.random.default_rng(seed)
    is_val = np.zeros(len(cells), dtype=bool)
    is_val[rng.permutation(len(cells))[: round(VAL_SHARE * len(cells))]] = True
    rows = []
    for i, (c, e, v) in enumerate(cells):
        row = dict.fromkeys(COLUMNS, "")
        row.update(
            scenario_id=f"S{i + 1:03d}", category=c, evidence=e, variant=v,
            split="val" if is_val[i] else "test",
        )  # fmt: skip
        rows.append(row)
    return rows


def write(rows: Sequence[dict], out: str | Path) -> None:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)


def read(path: str | Path) -> list[dict]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _labels(row: dict) -> list[str]:
    return sorted({x.strip() for x in row["labels"].split(";") if x.strip()})


def check(rows: Sequence[dict], categories: Sequence[str]) -> dict:
    """Coverage and completeness. `ready` is True only when every scenario is authored,
    reviewed and resolved, and the set covers every category and all three actions."""
    issues: list[str] = []
    for r in rows:
        sid = r["scenario_id"]
        if not r["caption"].strip() and r["evidence"] != "image_only":
            issues.append(f"{sid}: no caption")
        if not (r["image_file"].strip() or r["image_description"].strip()):
            issues.append(f"{sid}: no image")
        for col in ("action_author", "action_reviewer", "action_final"):
            if r[col] and r[col] not in ACTIONS:
                issues.append(f"{sid}: {col} {r[col]!r} is not one of {ACTIONS}")
        if not r["action_author"] or not r["action_reviewer"]:
            issues.append(f"{sid}: author and reviewer action both needed")
        elif r["action_author"] != r["action_reviewer"] and not r["action_final"]:
            issues.append(f"{sid}: disagreement not adjudicated")
        bad = [x for x in _labels(r) if x not in categories]
        if bad:
            issues.append(f"{sid}: unknown labels {bad}")
    final = [final_action(r) for r in rows]
    by_action = Counter(a for a in final if a)
    covered = {r["category"] for r in rows if r["category"]}
    gaps = [f"category {c} has no scenario" for c in categories if c not in covered]
    gaps += [f"no scenario expects {a}" for a in ACTIONS if by_action[a] == 0]
    reviewed = [r for r in rows if r["action_author"] and r["action_reviewer"]]
    agree = sum(r["action_author"] == r["action_reviewer"] for r in reviewed)
    return {
        "n": len(rows),
        "by_evidence": dict(Counter(r["evidence"] for r in rows)),
        "by_split": dict(Counter(r["split"] for r in rows)),
        "by_final_action": dict(by_action),
        "author_reviewer_agreement": round(agree / len(reviewed), 4) if reviewed else None,
        "n_reviewed": len(reviewed),
        "gaps": gaps,
        "issues": issues[:50],
        "n_issues": len(issues),
        "ready": not issues and not gaps,
    }


REVIEW_COLUMNS = (
    "scenario_id", "category", "evidence", "image_description", "image_file", "caption",
    "action_reviewer", "reason_reviewer",
)  # fmt: skip


def review_sheet(rows: Sequence[dict], out: str | Path, seed: int = 20261130) -> int:
    """The reviewer's own sheet: the post only, in a new seeded order. No author action, no
    author reason, no labels, no split, so the review is blind to the author (D-094c)."""
    order = np.random.default_rng(seed + 7).permutation(len(rows))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for i in order:
            w.writerow({**rows[i], "action_reviewer": "", "reason_reviewer": ""})
    return len(rows)


def merge_review(rows: list[dict], review: Sequence[dict]) -> list[dict]:
    by_id = {r["scenario_id"]: r for r in review}
    missing = [r["scenario_id"] for r in rows if r["scenario_id"] not in by_id]
    if missing:
        raise ValueError(f"review sheet misses {len(missing)} scenarios: {missing[:5]}")
    for r in rows:
        rv = by_id[r["scenario_id"]]
        r["action_reviewer"], r["reason_reviewer"] = rv["action_reviewer"], rv["reason_reviewer"]
    return rows


def final_action(r: dict) -> str:
    if r["action_final"]:
        return r["action_final"]
    if r["action_author"] and r["action_author"] == r["action_reviewer"]:
        return r["action_author"]
    return ""


def build(
    rows: Sequence[dict], categories: Sequence[str], manifest_out: str | Path,
    reference_out: str | Path,
) -> dict:  # fmt: skip
    rep = check(rows, categories)
    if not rep["ready"]:
        raise ValueError(f"scenarios not ready: {rep['gaps'] + rep['issues'][:5]}")
    df = pd.DataFrame(
        {
            "item_id": [f"scenario_{r['scenario_id']}" for r in rows],
            "dataset": "scenarios",
            "group_id": [f"scenario_{r['scenario_id']}" for r in rows],
            "post_id": [r["scenario_id"] for r in rows],
            "image_url": [r["image_file"] or None for r in rows],
            "image_sha256": None,
            "caption": [r["caption"] or None for r in rows],
            "unit": "post",
            "synthetic": True,
            "source_labels": [[] for _ in rows],
            "labels": [_labels(r) for r in rows],
            "split": [r["split"] for r in rows],
        }
    )
    sha = manifest.write(df, manifest_out)
    # test-scenario actions enter the reference only once the test split is unlocked
    # (policy-v1.0): before the freeze, nothing downstream can see them (review of D-094)
    from ppc import guard

    try:
        guard.assert_split_allowed("test")
        test_open = True
    except guard.TestSplitLocked:
        test_open = False
    Path(reference_out).parent.mkdir(parents=True, exist_ok=True)
    held = 0
    with Path(reference_out).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "expected_action", "basis"])
        for r in rows:
            if r["split"] == "test" and not test_open:
                held += 1
                continue
            basis = "adjudicated" if r["action_final"] else "agreed"
            w.writerow([f"scenario_{r['scenario_id']}", final_action(r), basis])
    return {
        "n_scenarios": len(rows),
        "manifest_sha256": sha,
        "rows_in_manifest": len(df),
        "test_actions_held_until_policy_v1": held,
    }


def main(argv: Sequence[str] | None = None) -> None:
    from ppc.labels.mapping import MappingTable

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mapping", default="data/label_mapping.csv")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("out")
    p.add_argument("--seed", type=int, default=20261130)
    p.add_argument("--per-cell", type=int, default=1)
    p.add_argument("--harmless", type=int, default=N_HARMLESS)
    c = sub.add_parser("check")
    c.add_argument("csv")
    c.add_argument("--out")
    rs = sub.add_parser("review-sheet")
    rs.add_argument("csv")
    rs.add_argument("out")
    mr = sub.add_parser("merge-review")
    mr.add_argument("csv")
    mr.add_argument("review")
    b = sub.add_parser("build")
    b.add_argument("csv")
    b.add_argument("manifest_out")
    b.add_argument("reference_out")
    a = ap.parse_args(argv)
    cats = MappingTable.load(a.mapping).categories
    if a.cmd == "plan":
        if Path(a.out).exists():
            raise SystemExit(f"{a.out} exists; refusing to overwrite authored scenarios")
        rows = plan(cats, a.seed, a.per_cell, a.harmless)
        write(rows, a.out)
        print(f"{len(rows)} scenario slots → {a.out}")
    elif a.cmd == "review-sheet":
        print(f"{review_sheet(read(a.csv), a.out)} scenarios → {a.out} (no author actions)")
    elif a.cmd == "merge-review":
        write(merge_review(read(a.csv), read(a.review)), a.csv)
        print(f"reviewer actions merged into {a.csv}")
    elif a.cmd == "check":
        rep = check(read(a.csv), cats)
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(json.dumps(rep, indent=2) + "\n")
        print(json.dumps(rep, indent=2))
    else:
        print(build(read(a.csv), cats, a.manifest_out, a.reference_out))


if __name__ == "__main__":
    main()
