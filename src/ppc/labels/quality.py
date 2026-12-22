"""Quality statistics of one annotator's sheet: catch fatigue and shortcuts early (D-118).

From the finished rows and their confirm timestamps (`annotation_timestamp`, written by
tools/annotator.html when a post is confirmed): share of "yes", null and uncertain per
category; seconds per post inside a session; posts confirmed faster than `FAST_S`;
sessions (a gap over `BREAK_MIN` minutes starts a new one) and the longest; the longest run
of posts with every category "no", in the order they were labelled. Warnings are prompts
to look, never automatic corrections: nothing in the sheet is changed or dropped.

Run: uv run python -m ppc.labels.quality data/annotations/a.csv --out results/p1/quality_a.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import pandas as pd

from ppc import runtime
from ppc.labels import schema
from ppc.labels.schema import CATEGORIES

FAST_S = 3.0  # a post confirmed this soon after the previous one was probably not read
BREAK_MIN = 30.0  # a longer gap starts a new session
MAX_SESSION_MIN = 90.0  # guide: sessions of at most 60-90 minutes
MAX_FAST_SHARE = 0.10
MAX_ALL_NO_RUN = 30


def _ts(v: str) -> datetime:
    return datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def stats(sheet: pd.DataFrame) -> dict:
    done = sheet[[schema.is_done(r) for _, r in sheet.iterrows()]].copy()
    out: dict = {
        "provenance": runtime.provenance(),
        "annotators": sorted({str(a) for a in sheet["annotator_id"]} - {""}),
        "posts": len(sheet),
        "done": len(done),
        "categories": {},
        "warnings": [],
    }
    if done.empty:
        return out
    for c in CATEGORIES:
        v = done[c.column].astype(str)
        out["categories"][c.id] = {
            "name": c.name,
            "yes_share": round(float((v == schema.PRESENT).mean()), 4),
            "null_share": round(float((v == schema.NOT_ASSESSABLE).mean()), 4),
        }
    out["uncertain_share"] = round(float((done["uncertainty_flag"] == "1").mean()), 4)
    out["no_category_share"] = round(
        float(sum(not schema.positives(r) for _, r in done.iterrows()) / len(done)), 4
    )

    done["_t"] = [_ts(t) for t in done["annotation_timestamp"]]
    done = done.sort_values(["_t", "post_id"], kind="stable")
    times = list(done["_t"])
    gaps = [(b - a).total_seconds() for a, b in itertools.pairwise(times)]
    in_session = [g for g in gaps if g <= BREAK_MIN * 60]
    sessions, start = [], 0
    for i, g in enumerate(gaps, start=1):
        if g > BREAK_MIN * 60:
            sessions.append((start, i - 1))
            start = i
    sessions.append((start, len(times) - 1))
    lengths = [(times[e] - times[s]).total_seconds() / 60 for s, e in sessions]
    fast = sum(g < FAST_S for g in in_session)
    run = best = 0
    for _, r in done.iterrows():
        all_no = all(str(r[c.column]) == schema.ABSENT for c in CATEGORIES)
        run = run + 1 if all_no else 0
        best = max(best, run)
    out["timing"] = {
        "sessions": len(sessions),
        "posts_per_session_max": max(e - s + 1 for s, e in sessions),
        "longest_session_min": round(max(lengths), 1),
        "median_seconds_per_post": round(statistics.median(in_session), 1) if in_session else None,
        "fast_posts": fast,
        "fast_share": round(fast / len(in_session), 4) if in_session else None,
        "longest_all_no_run": best,
        "first": times[0].isoformat(),
        "last": times[-1].isoformat(),
    }
    t = out["timing"]
    if t["fast_share"] is not None and t["fast_share"] > MAX_FAST_SHARE:
        out["warnings"].append(
            f"{t['fast_posts']} posts ({t['fast_share']:.0%}) confirmed under {FAST_S:.0f} s "
            "after the previous one: check they were read"
        )
    if t["longest_session_min"] > MAX_SESSION_MIN:
        out["warnings"].append(
            f"a session of {t['longest_session_min']:.0f} min: the guide asks for breaks "
            f"after {MAX_SESSION_MIN:.0f} min"
        )
    if best >= MAX_ALL_NO_RUN:
        out["warnings"].append(
            f"{best} posts in a row with every category 'no': re-check a few of them"
        )
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sheet")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = stats(schema.read(a.sheet))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: res[k] for k in ("done", "timing", "warnings") if k in res}, indent=2))


if __name__ == "__main__":
    main()
