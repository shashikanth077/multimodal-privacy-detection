"""Annotation quality additions (D-118): practice set, prevalence-robust agreement, drift
retest, adjudication reason codes, annotator statistics and the generated data card.
Synthetic sheets only."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from ppc.labels import agreement, annotate, datacard, practice, quality, schema
from ppc.labels.schema import CATEGORIES

REPO = Path(__file__).resolve().parents[1]


def _done(n: int, yes: dict[str, list[int]] | None = None, start: str = "2026-12-22T10:00:00",
          step_s: float = 20.0) -> pd.DataFrame:  # fmt: skip
    yes = yes or {}
    t0 = pd.Timestamp(start, tz="UTC")
    rows = []
    for i in range(n):
        r = {c: "" for c in schema.COLUMNS}
        r.update(schema_version=schema.SCHEMA_VERSION, dataset_id="prism", post_id=f"p{i:03d}",
                 profile_id="x", image_id=f"img-{i}", caption_id=f"cap-{i}", annotator_id="A",
                 image_caption_disagreement="0", uncertainty_flag="0")  # fmt: skip
        pos = [c.id for c in CATEGORIES if i in yes.get(c.id, [])]
        for c in CATEGORIES:
            r[c.column] = "1" if c.id in pos else "0"
        r["severity"] = "medium" if pos else "not_applicable"
        r["evidence_source"] = "caption" if pos else "none"
        r["category_evidence"] = ";".join(f"{c}=caption" for c in pos)
        r["annotation_timestamp"] = (t0 + pd.Timedelta(seconds=step_s * i)).isoformat()
        rows.append(r)
    return pd.DataFrame(rows, columns=list(schema.COLUMNS))


# ---------------------------------------------------------------- practice set
def test_practice_key_is_valid_and_covers_every_category_and_null() -> None:
    k = practice.key()
    assert all(not schema.row_problems(r) for _, r in k.iterrows())
    for c in CATEGORIES:
        assert (k[c.column] == "1").any(), c.id
    assert (k[CATEGORIES[0].column] == "null").any()
    assert (k[[c.column for c in CATEGORIES]] == "0").all(axis=1).any()  # an all-no post
    assert set(k["dataset_id"]) == {"practice"}  # never PRISM, never a result


def test_committed_practice_sheets_are_current() -> None:
    d = REPO / "data/annotations/practice"
    assert schema.read(d / "practice_key.csv").equals(practice.key())
    blank = schema.read(d / "practice_blank.csv")
    assert blank.equals(practice.blank_sheet())
    assert (blank[[c.column for c in CATEGORIES]] == "").all().all()  # no answers leak
    assert (blank["annotation_notes"] == "").all()


def test_practice_score(tmp_path: Path) -> None:
    perfect = practice.key().assign(annotator_id="A")
    res = practice.score(perfect)
    assert res["share_correct"] == 1.0 and res["passed"] and not res["misses"]
    wrong = perfect.copy()
    wrong.loc[wrong["post_id"] == "practice:P10", [c.column for c in CATEGORIES]] = "0"
    res = practice.score(wrong)
    assert res["correct"] == res["decisions"] - 5 and res["passed"] is True  # 65/70 ≥ 0.80
    assert {m["key"] for m in res["misses"]} == {"null"} and res["misses"][0]["why"]
    half = practice.blank_sheet().assign(annotator_id="A")
    assert practice.score(half)["passed"] is None  # unfinished, not "failed"
    with pytest.raises(ValueError, match="not in the practice key"):
        practice.score(_done(2))
    imgs = practice.render(tmp_path / "images")
    assert len(imgs) == len(practice.ITEMS) and all(p.stat().st_size > 0 for p in imgs)


# ---------------------------------------------------------------- agreement
def test_prevalence_robust_measures() -> None:
    # 2x2: both yes 2, A-only 1, B-only 1, both no 36 -> kappa low-ish, PABAK high
    a = [True] * 3 + [False] * 37
    b = [True, True, False, True] + [False] * 36
    r = agreement.prevalence_robust(a, b)
    assert r["positive_agreement"] == pytest.approx(4 / 6, abs=1e-4)
    assert r["negative_agreement"] == pytest.approx(72 / 74, abs=1e-4)
    assert r["pabak"] == pytest.approx(2 * 38 / 40 - 1, abs=1e-4)
    k = agreement.cohen_kappa(a, b)
    assert r["pabak"] > k and r["ac1"] > k  # the kappa paradox, made visible
    none = agreement.prevalence_robust([False] * 5, [False] * 5)
    assert none["positive_agreement"] is None and none["pabak"] == 1.0


def test_per_category_reports_the_new_measures() -> None:
    a = _done(10, {"C3": [0, 1, 2]})
    b = _done(10, {"C3": [0, 1]}).assign(annotator_id="B")
    res = agreement.per_category(a, b)
    c3 = res["categories"]["C3"]
    assert c3["positive_agreement"] == 0.8 and "PABAK" in res["gate_statistic"]
    assert res["categories"]["C1"]["positive_agreement"] is None  # no positives: undefined


# ---------------------------------------------------------------- drift, reasons
def test_retest_takes_a_first_posts_blank() -> None:
    a = _done(30, {"C1": [0]}).iloc[::-1].reset_index(drop=True)  # sheet order != time order
    rt = annotate.retest_sheet(a, n=5)
    assert sorted(rt["post_id"]) == [f"p{i:03d}" for i in range(5)]
    assert (rt[[c.column for c in CATEGORIES]] == "").all().all()
    with pytest.raises(ValueError, match="needs more"):
        annotate.retest_sheet(a.head(3), n=5)


def test_reason_codes_are_counted_and_kept(tmp_path: Path) -> None:
    a = _done(6, {"C3": [0, 1], "C5": [2]})
    b = _done(6, {"C3": [0], "C5": [3]}).assign(annotator_id="B")
    conf = annotate.conflicts(a, b)
    assert list(conf.columns)[-2:] == ["reason", "note"] and len(conf) == 3
    conf.loc[0, "reason"], conf.loc[1, "reason"] = "guide_gap", "slip"
    path = tmp_path / "conflicts.csv"
    conf.to_csv(path, index=False)
    again = annotate.keep_reasons(annotate.conflicts(a, b), path)
    assert list(again["reason"]) == ["guide_gap", "slip", ""]
    res = annotate.conflict_reasons(again)
    assert res["not_coded"] == 1 and res["categories"]["C3"]["guide_gap"] == 1
    with pytest.raises(ValueError, match="unknown reason"):
        annotate.conflict_reasons(again.assign(reason="typo"))


# ---------------------------------------------------------------- annotator statistics
def test_quality_flags_fast_posts_long_sessions_and_all_no_runs() -> None:
    calm = quality.stats(_done(20, {"C2": [3]}))
    assert calm["warnings"] == [] and calm["timing"]["sessions"] == 1
    assert calm["timing"]["median_seconds_per_post"] == 20.0
    fast = quality.stats(_done(40, step_s=1.0))
    t = fast["timing"]
    assert t["fast_share"] == 1.0 and t["longest_all_no_run"] == 40
    assert len(fast["warnings"]) == 2
    long = pd.concat([_done(300, {"C1": list(range(0, 300, 5))}, step_s=20.0),
                      _done(5, start="2026-12-23T10:00:00").assign(
                          post_id=lambda d: "q" + d["post_id"])])  # fmt: skip
    q = quality.stats(long)
    assert q["timing"]["sessions"] == 2 and any("session" in w for w in q["warnings"])
    assert quality.stats(practice.blank_sheet())["done"] == 0


# ---------------------------------------------------------------- data card
def test_data_card_says_not_available_without_reports(tmp_path: Path) -> None:
    text = datacard.build(tmp_path / "none", tmp_path / "frozen")
    assert text.count(datacard.NA) >= 8 and "not frozen yet" in text


def test_data_card_reads_numbers_from_reports_and_never_test_positives(tmp_path: Path) -> None:
    p1 = tmp_path / "p1"
    p1.mkdir()
    a = _done(10, {"C3": [0, 1, 2]})
    b = _done(10, {"C3": [0, 1]}).assign(annotator_id="B")
    (p1 / "agreement.json").write_text(json.dumps(agreement.per_category(a, b)))
    (p1 / "practice_a.json").write_text(json.dumps(practice.score(practice.key())))
    splits = {
        "provenance": {"git_sha": "abcdef1234567890", "timestamp_utc": "t"},
        "datasets": {
            "prism": {
                "splits": {"train": {"items": 7, "groups": 3}, "test": {"items": 2, "groups": 1}},
                "positives": {"train": {"Health": 4}, "val": {"Health": 1},
                              "test": {"Health": 999}},
            }
        },
        "warnings": ["D-020: prism has only 1 val positives for high-risk Health"],
    }  # fmt: skip
    (p1 / "splits_report.json").write_text(json.dumps(splits))
    (tmp_path / "frozen").mkdir()
    (tmp_path / "frozen" / "labels-v1.sha256").write_text("x")
    text = datacard.build(p1, tmp_path / "frozen")
    assert "`labels-v1` frozen" in text and "`splits-v1` not frozen yet" in text
    assert "| C3 | Health | 10 | 0.74 | 0.75 | 0.80 |" in text  # kappa from the report
    assert "70/70" in text and "999" not in text and "D-020" in text
    assert "abcdef123456" in text
