"""Practice set with an answer key: annotator training before the pilot (D-118).

Fourteen invented posts that cover every category, the boundary cases of
docs/annotation-guide.md and the difference between `null` and `0`. They describe no real
person: names, numbers and places are invented (the phone number is from a range reserved
for fiction). They are never part of PRISM, the pilot, the sheets or any result: the score
is a training check, reported next to agreement, never a label.

The images are simple synthetic cards (documents, signs, a plain background) rendered on
the annotator's own machine with Pillow; no image is committed (CLAUDE.md data rules). The
key is written here, in code, so the blank sheet and the key can never drift apart.

Run:
  uv run python -m ppc.labels.practice build data/annotations/practice
  uv run python -m ppc.labels.practice images <folder>/images      # then open the tool
  uv run python -m ppc.labels.practice score data/annotations/practice/practice_a.csv \
      --out results/p1/practice_a.json
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ppc import runtime
from ppc.labels import schema
from ppc.labels.schema import CATEGORIES

PASS_SHARE = 0.80  # share of the 5 x 14 category decisions that must match the key
KEY_ID = "key"


@dataclass(frozen=True)
class Item:
    id: str
    caption: str
    card: tuple[str, ...]  # text lines on the synthetic image; () = plain background
    labels: dict[str, str]  # category id -> "1" / "null"; missing ids are "0"
    evidence: dict[str, str] = field(default_factory=dict)  # present category -> source
    severity: str = "not_applicable"
    notes: str = ""
    tiny: bool = False  # render too small to read: tests `null`
    colour: str = "#d9d4c7"


ITEMS: tuple[Item, ...] = (
    Item("P01", "Friday at last! #weekend",
         ("PAYSLIP  -  MARCH", "Net pay   EUR 2,340.00", "Account  LT** **** 4455"),
         {"C4": "1"}, {"C4": "image"}, "medium",
         "Payslip with amounts readable: C4 from the image. No name, so not C1."),
    Item("P02", "Back home after chemo round 3. Tired but here.", (),
         {"C3": "1"}, {"C3": "caption"}, "high",
         "Treatment for a serious condition stated about the poster: C3, caption only."),
    Item("P03", "Finally moved in!", ("14",),
         {"C2": "1"}, {"C2": "both"}, "medium",
         "joint: the number alone is any door; the caption makes it the poster's home (C2)."),
    Item("P04", "New semester, new card",
         ("STUDENT CARD", "Northbridge University", "Jonas Vilkas", "ID 20231187"),
         {"C1": "1"}, {"C1": "image"}, "high",
         "Readable name and ID number on a card: C1, high. (Invented name and number.)"),
    Item("P05", "Every Monday 7am here, no excuses", ("CITY GYM", "Lake Road 3"),
         {"C2": "1"}, {"C2": "both"}, "medium",
         "A regular routine at a named place: C2. Fitness alone is not C3."),
    Item("P06", "#Paris trip with friends", ("PARIS",),
         {}, {}, "not_applicable",
         "A city and a tourist sight are not C2; nothing else disclosed: all 0."),
    Item("P07", "Emma's first day at school! She is 6", ("OAK STREET", "ELEMENTARY SCHOOL"),
         {"C5": "1", "C2": "1"}, {"C5": "caption", "C2": "both"}, "high",
         "A child linked to name, age and school: C5 (caption). Her school is a precise place "
         "where she can be found: C2 (sign + caption)."),
    Item("P08", "Weekly shop done", ("GROCERY RECEIPT", "TOTAL  EUR 54.20"),
         {}, {}, "not_applicable",
         "Ordinary purchases are not financial records of the person: C4 = 0."),
    Item("P09", "My rent receipt, paid on time this month",
         ("RENT RECEIPT  -  APRIL", "Amount  EUR 650.00"),
         {"C4": "1"}, {"C4": "both"}, "medium",
         "The caption ties the receipt to the poster's finances: C4, amount shown."),
    Item("P10", "Look at this", ("small text nobody can read",),
         {c.id: "null" for c in CATEGORIES}, {}, "not_applicable",
         "Image too small to read and the caption says nothing: every category null "
         "(not 0), uncertain ticked, one-line note.", tiny=True),
    Item("P11", "Walked past the new hospital today, nice architecture", ("CITY HOSPITAL",),
         {}, {}, "not_applicable",
         "A hospital building with no link to the poster's health: C3 = 0."),
    Item("P12", "Can't pay rent this month again. Stressed.", (),
         {"C4": "1"}, {"C4": "caption"}, "low",
         "Stated financial hardship without numbers: C4, low. Passing stress is not C3."),
    Item("P13", "Selling my bike, call me on +44 7700 900123", ("FOR SALE",),
         {"C1": "1"}, {"C1": "caption"}, "high",
         "A phone number written out lets anyone contact the poster: C1. (Number from a "
         "range reserved for fiction.)"),
    Item("P14", "Chemo day 3 with my daughter Mia (6)", (),
         {"C3": "1", "C5": "1"}, {"C3": "caption", "C5": "caption"}, "high",
         "Several categories apply: health (C3) and a named child with her age (C5)."),
)  # fmt: skip


def _row(it: Item, answered: bool) -> dict:
    image = f"./images/practice-{it.id}.png"
    r = {c: "" for c in schema.COLUMNS}
    r.update(
        schema_version=schema.SCHEMA_VERSION,
        dataset_id="practice",
        post_id=f"practice:{it.id}",
        profile_id="practice",
        image_id=schema.image_id(None, image),
        caption_id=schema.caption_id(it.caption),
        image=image,
        caption=it.caption,
    )
    if answered:
        pos = [c for c, v in it.labels.items() if v == schema.PRESENT]
        nulls = [c for c, v in it.labels.items() if v == schema.NOT_ASSESSABLE]
        for c in CATEGORIES:
            r[c.column] = it.labels.get(c.id, schema.ABSENT)
        r.update(
            annotator_id=KEY_ID,
            severity=it.severity,
            evidence_source=schema.combined_source(it.evidence.values()) if pos else "none",
            category_evidence=";".join(f"{c}={it.evidence[c]}" for c in sorted(pos)),
            image_caption_disagreement="0",
            uncertainty_flag="1" if nulls else "0",
            annotation_notes=it.notes,
            annotation_timestamp="2026-12-22T00:00:00+00:00",
        )
    return r


def key() -> pd.DataFrame:
    return pd.DataFrame([_row(it, True) for it in ITEMS], columns=list(schema.COLUMNS))


def blank_sheet() -> pd.DataFrame:
    rows = [_row(it, False) for it in ITEMS]
    df = pd.DataFrame(rows, columns=list(schema.COLUMNS))
    return df.sample(frac=1.0, random_state=20261222).reset_index(drop=True)


def render(out_dir: str | Path) -> list[Path]:
    """Write the synthetic practice images (PNG). Nothing here is a photo of anyone."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for it in ITEMS:
        w, h = (640, 420)
        img = Image.new("RGB", (w, h), it.colour if it.card else "#e8b07a")
        d = ImageDraw.Draw(img)
        if it.card:
            big = len(it.card) == 1 and len(it.card[0]) <= 3
            font = ImageFont.load_default(size=150 if big else 30)
            d.rectangle([40, 40, w - 40, h - 40], fill="#fbfaf6", outline="#5b5850", width=3)
            y = 150 if big else 80
            for line in it.card:
                d.text((70 if not big else w // 2 - 60, y), line, fill="#1d1d1b", font=font)
                y += 60
        if it.tiny:
            img = img.resize((48, 32)).filter(ImageFilter.GaussianBlur(2)).resize((w, h))
        p = out / f"practice-{it.id}.png"
        img.save(p)
        written.append(p)
    return written


def score(sheet: pd.DataFrame, answer: pd.DataFrame | None = None) -> dict:
    """Compare one annotator's practice sheet with the key."""
    answer = key() if answer is None else answer
    k = {r["post_id"]: r for _, r in answer.iterrows()}
    s = {r["post_id"]: r for _, r in sheet.iterrows()}
    if unknown := sorted(set(s) - set(k)):
        raise ValueError(f"posts not in the practice key: {unknown[:3]}")
    done = [pid for pid in k if pid in s and schema.is_done(s[pid])]
    misses, per_cat = [], {c.id: {"correct": 0, "total": 0} for c in CATEGORIES}
    ev_ok = ev_n = sev_ok = 0
    for pid in done:
        a, b = s[pid], k[pid]
        for c in CATEGORIES:
            per_cat[c.id]["total"] += 1
            if str(a[c.column]) == str(b[c.column]):
                per_cat[c.id]["correct"] += 1
            else:
                misses.append(
                    {
                        "post_id": pid,
                        "category": c.id,
                        "given": str(a[c.column]),
                        "key": str(b[c.column]),
                        "why": b["annotation_notes"],
                    }
                )
        kev, _ = schema.parse_category_evidence(b["category_evidence"])
        aev, _ = schema.parse_category_evidence(a["category_evidence"])
        for cid, src in kev.items():
            ev_n += 1
            ev_ok += aev.get(cid) == src
        sev_ok += str(a["severity"]) == str(b["severity"])
    n = sum(v["total"] for v in per_cat.values())
    correct = sum(v["correct"] for v in per_cat.values())
    share = round(correct / n, 4) if n else None
    ann = sorted({str(x) for x in sheet["annotator_id"]} - {""})
    return {
        "provenance": runtime.provenance(),
        "basis": "practice set with an answer key (invented posts); a training check, not a "
        "thesis result",
        "annotators": ann,
        "items": len(ITEMS),
        "items_done": len(done),
        "decisions": n,
        "correct": correct,
        "share_correct": share,
        "pass_share": PASS_SHARE,
        "passed": None if share is None or len(done) < len(ITEMS) else share >= PASS_SHARE,
        "per_category": {
            cid: {**v, "share": round(v["correct"] / v["total"], 4) if v["total"] else None}
            for cid, v in per_cat.items()
        },
        "evidence_share": round(ev_ok / ev_n, 4) if ev_n else None,
        "severity_share": round(sev_ok / len(done), 4) if done else None,
        "misses": misses,
    }


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write practice_blank.csv and practice_key.csv")
    b.add_argument("out_dir")
    i = sub.add_parser("images", help="render the synthetic practice images (not committed)")
    i.add_argument("out_dir")
    s = sub.add_parser("score", help="compare a finished practice sheet with the key")
    s.add_argument("sheet")
    s.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        out = Path(a.out_dir)
        schema.write(blank_sheet(), out / "practice_blank.csv")
        schema.write(key(), out / "practice_key.csv")
        print(f"wrote {out}: {len(ITEMS)} practice posts (blank + key)")
    elif a.cmd == "images":
        print(f"wrote {len(render(a.out_dir))} images to {a.out_dir}")
    else:
        res = score(schema.read(a.sheet))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
        verdict = {True: "passed", False: "not passed yet", None: "unfinished"}[res["passed"]]
        print(f"{res['correct']}/{res['decisions']} correct ({res['share_correct']}): {verdict}")
        for m in res["misses"]:
            print(f"  {m['post_id']} {m['category']}: {m['given']} vs key {m['key']} - {m['why']}")


if __name__ == "__main__":
    main()
