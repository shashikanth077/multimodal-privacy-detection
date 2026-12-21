"""Annotation schema post-labels-v2 (D-096): five categories, 1 / 0 / null, severity, evidence,
sheets, validation, agreement before adjudication, reference and PRISM finalisation."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from ppc.data import finalize, manifest, split
from ppc.labels import agreement, annotate, schema, validate
from ppc.labels.mapping import MappingTable

REPO = Path(__file__).resolve().parents[1]
C = {c.id: c.column for c in schema.CATEGORIES}


def prism_df(n_people: int = 30) -> pd.DataFrame:
    rows = []
    for p in range(n_people):
        for k in range(3):
            rows.append(
                {
                    "item_id": f"prism:P{p}:{k}",
                    "dataset": "prism",
                    "group_id": f"P{p}",
                    "post_id": str(k),
                    "image_url": f"./images/{p}_{k}.jpg",
                    "image_sha256": f"{p:04d}{k}" * 10,
                    "caption": f"post {k} of person {p}",
                    "unit": "post",
                    "synthetic": True,
                    "source_labels": ["health status", "location", "religious belief"],
                    "labels": [],
                    "split": None,
                }
            )
    return pd.DataFrame(rows)


def answer(row: pd.Series | dict, who: str = "A", **cats: str) -> dict:
    """Fill one row: categories given as C3='1' etc., the rest '0'."""
    r = dict(row)
    for cid, col in C.items():
        r[col] = cats.get(cid, "0")
    pos = [cid for cid in C if r[C[cid]] == "1"]
    r.update(
        annotator_id=who,
        severity="medium" if pos else "not_applicable",
        evidence_source="caption" if pos else "none",
        category_evidence=";".join(f"{c}=caption" for c in pos),
        image_caption_disagreement="0",
        uncertainty_flag="1" if "null" in cats.values() else "0",
        annotation_notes="cannot read the sign" if "null" in cats.values() else "",
        annotation_timestamp="2026-12-21T10:00:00Z",
    )
    return r


def filled(sheet: pd.DataFrame, who: str = "A") -> pd.DataFrame:
    rows = []
    for i, r in sheet.iterrows():
        cats = {"C3": "1"} if i % 5 == 0 else {"C2": "1"} if i % 17 == 0 else {}
        rows.append(answer(r, who, **cats))
    return pd.DataFrame(rows)[list(schema.COLUMNS)]


@pytest.fixture
def sheet(tmp_path) -> pd.DataFrame:
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(30), pr)
    return annotate.make_sheet([pr])[0]


# ------------------------------------------------------------------ taxonomy


def test_mapping_table_names_the_five_schema_categories() -> None:
    table = MappingTable.load(REPO / "data" / "label_mapping.csv")
    assert schema.check_taxonomy(table.categories) == []
    assert len(table.categories) == 5
    assert table.tiers["Health"] == "high" and table.tiers["Location"] == "low"
    # profile attributes never become post labels on their own (requires_post_evidence)
    assert table.apply("prism", ["health status", "income", "location"]) == []
    assert table.apply("prism", ["health status"], post_evidence=["health status"]) == ["Health"]
    # categories outside the taxonomy are excluded, not silently mapped
    assert table.apply("finevip", ["Religious Beliefs-H", "Sensitive Behaviors-L"]) == []
    assert schema.check_taxonomy(["Health", "Minors"])  # missing categories reported


# ------------------------------------------------------------------ sheets


def test_sheet_is_blind_shuffled_v2_and_reports_exclusions(tmp_path) -> None:
    df = prism_df(5)
    df.loc[0, "caption"] = " "
    df.loc[1, "image_url"] = None
    pr = tmp_path / "pr.parquet"
    manifest.write(df, pr)
    s, rep = annotate.make_sheet([pr])
    assert list(s.columns) == list(schema.COLUMNS) and len(s) == 13
    assert rep["excluded_no_caption"] == 1 and rep["excluded_no_image"] == 1
    text = " ".join(s.astype(str).to_numpy().ravel())
    assert "health status" not in text and "religious" not in text  # no profile hints
    assert (s[list(schema.ANSWER_COLUMNS)] == "").all().all()
    assert (s["schema_version"] == schema.SCHEMA_VERSION).all()
    assert s["post_id"].tolist() != sorted(s["post_id"])
    assert s.equals(annotate.make_sheet([pr])[0])  # same seed → same order
    assert (
        s["caption_id"].str.startswith("cap-").all() and s["image_id"].str.startswith("img-").all()
    )


def test_duplicate_post_ids_refused(tmp_path) -> None:
    # one manifest already refuses duplicates on write; two manifests may still collide
    p1, p2 = tmp_path / "a.parquet", tmp_path / "b.parquet"
    manifest.write(prism_df(2), p1)
    manifest.write(prism_df(1), p2)
    with pytest.raises(ValueError, match="duplicate post ids"):
        annotate.make_sheet([p1, p2])


def test_pilot_same_posts_new_order_and_excluded_from_b(sheet) -> None:
    copies = annotate.pilot_sheets(sheet, n=12)
    assert set(copies) == set(annotate.PILOT_COPIES)
    ids = [list(df["post_id"]) for df in copies.values()]
    assert all(set(x) == set(ids[0]) and len(x) == 12 for x in ids)
    assert ids[0] != ids[2]
    assert all((df[list(schema.ANSWER_COLUMNS)] == "").all().all() for df in copies.values())
    assert annotate.pilot_sheets(sheet, n=12)["pilot_a"].equals(copies["pilot_a"])
    b = annotate.stratified_sample(filled(sheet), n=15, per_category=3, exclude=ids[0])
    assert not set(b["post_id"]) & set(ids[0])
    with pytest.raises(ValueError):
        annotate.pilot_sheets(sheet, n=0)


def test_stratified_sample_covers_rare_category_and_is_blank(sheet) -> None:
    a = filled(sheet)
    b = annotate.stratified_sample(a, n=20, per_category=3)
    assert len(b) == 20 and (b[list(schema.ANSWER_COLUMNS)] == "").all().all()
    rare = set(a.loc[a[C["C2"]] == "1", "post_id"])
    assert len(rare & set(b["post_id"])) >= 3


# ------------------------------------------------------------------ row rules


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({C["C1"]: "2"}, "not in"),
        ({C["C1"]: ""}, "not annotated"),
        ({"severity": "not_applicable"}, "needs severity"),
        ({"severity": "extreme"}, "severity"),
        ({"evidence_source": "none"}, "contradicts"),
        ({"evidence_source": "telepathy"}, "evidence_source"),
        ({"category_evidence": "C3=image;C4=image"}, "not marked present"),
        ({"category_evidence": "C3=image"}, "disagrees"),
        ({C["C2"]: "null"}, "uncertainty_flag"),
        ({"uncertainty_flag": "1"}, "annotation_notes"),
        ({"annotator_id": ""}, "annotator_id"),
        ({"annotation_timestamp": "yesterday"}, "ISO 8601"),
        ({"image_caption_disagreement": "yes"}, "0 or 1"),
    ],
)
def test_row_rules(sheet, change, message) -> None:
    r = answer(sheet.iloc[0], C3="1")
    assert schema.row_problems(r) == []
    r.update(change)
    assert any(message in p for p in schema.row_problems(r)), schema.row_problems(r)


def test_negative_post_rules(sheet) -> None:
    r = answer(sheet.iloc[0])
    assert schema.row_problems(r) == []
    r["severity"] = "low"
    assert any("not_applicable" in p for p in schema.row_problems(r))
    r = answer(sheet.iloc[0])
    r["evidence_source"] = "image"
    assert any("needs at least one present" in p for p in schema.row_problems(r))
    # null is allowed, never counted as absent
    r = answer(sheet.iloc[0], C2="null")
    assert schema.row_problems(r) == [] and schema.not_assessable(r) == {"Location"}
    assert schema.positives(r) == set()


def test_validate_counts_duplicates_and_mixed_annotators(sheet) -> None:
    a = filled(sheet)
    rep = annotate.validate(a)
    assert rep["problems"] == [] and rep["annotated"] == len(a)
    assert rep["categories"]["C3"]["present"] == sum(i % 5 == 0 for i in range(len(a)))
    dup = pd.concat([a, a.iloc[[0]]], ignore_index=True)
    assert any("duplicate annotation" in p for p in annotate.validate(dup)["problems"])
    mixed = a.copy()
    mixed.loc[1, "annotator_id"] = "B"
    assert any("one annotator" in p for p in annotate.validate(mixed)["problems"])
    partial = schema.blank(a)
    assert annotate.validate(partial, allow_incomplete=True)["problems"] == []
    assert annotate.validate(partial)["problems"]  # a finished sheet must be complete


# ------------------------------------------------------------------ agreement / reference


def test_agreement_null_is_missing_not_negative(sheet) -> None:
    a = filled(sheet.iloc[:20], "A")
    b = filled(sheet.iloc[:20], "B")
    b.loc[0, C["C3"]] = "null"
    b.loc[0, ["uncertainty_flag", "annotation_notes"]] = ["1", "blurred"]
    res = agreement.per_category(a, b)
    c3 = res["categories"]["C3"]
    assert res["n_items"] == 20 and c3["n_both_assessable"] == 19 and c3["null_b"] == 1
    assert c3["kappa"] == 1.0 and res["stage"] == "pre-adjudication"
    with pytest.raises(ValueError, match="raw A and B"):
        annotate.check_independent(a, b.assign(annotator_id="adjudicated"))
    with pytest.raises(ValueError, match="--retest"):
        annotate.check_independent(a, a)
    annotate.check_independent(a, a, retest=True)


def test_conflicts_and_reference_require_adjudication(sheet) -> None:
    a = filled(sheet.iloc[:6], "A")
    b = filled(sheet.iloc[:6], "B")
    b.loc[1] = answer(b.loc[1], "B", C1="1")
    b.loc[2] = answer(b.loc[2], "B", C2="null")
    conf = annotate.conflicts(a, b)
    assert set(conf["category"]) == {"C1", "C2"} and conf["post_id"].nunique() == 2
    with pytest.raises(ValueError, match="not adjudicated"):
        annotate.reference(a, b, None)
    adj = annotate.adjudication_sheet(a, conf)
    assert (adj["annotator_id"] == "adjudicated").all() and len(adj) == 2
    adj.loc[0] = answer(adj.loc[0], "adjudicated", C1="1")
    adj.loc[1] = answer(adj.loc[1], "adjudicated", C2="null")
    ref, rep = annotate.reference(a, b, adj)
    assert rep["conflicting_posts"] == 2 and rep["adjudicated_posts"] == 2
    assert rep["not_assessable_labels"] == 1  # null stays null
    r = ref.set_index("post_id")
    assert r.loc[a.loc[1, "post_id"], C["C1"]] == "1" and (ref["annotator_id"] == "reference").all()
    v = validate.check_conflicts(a, b, adj)
    assert v["unresolved_posts"] == 0 and not v["errors"]
    assert validate.check_conflicts(a, b, None)["unresolved_posts"] == 2


# ------------------------------------------------------------------ validation report


def test_validation_report_finds_leakage_pairing_and_missing_files(tmp_path, sheet) -> None:
    df = split.assign(prism_df(10), seed=1)
    other = df[df["split"] != df.loc[0, "split"]].index[0]
    df.loc[other, "image_sha256"] = df.loc[0, "image_sha256"]  # same image in two splits
    pr = tmp_path / "pr.parquet"
    manifest.write(df, pr)
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "0_0.jpg").write_bytes(b"x")
    s = annotate.make_sheet([pr])[0]
    s.loc[0, "image"] = "./images/other.jpg"  # broken image-caption pairing
    sp = tmp_path / "a.csv"
    schema.write(s, sp)
    rep = validate.run([pr], [sp], image_root=tmp_path)
    assert not rep["valid"]
    text = " ".join(rep["errors"])
    assert "images appear in more than one split" in text
    assert "pairing" in text and "image files missing" in text
    assert rep["manifests"]["pr"]["missing_image_files"] == len(df) - 1


# ------------------------------------------------------------------ finalize


def test_finalize_uses_reference_and_leaves_out_null_posts() -> None:
    table = MappingTable.load(REPO / "data" / "label_mapping.csv")
    pr = prism_df(30)
    base = annotate.sheet_rows(pr.iloc[:3])
    ref = pd.DataFrame(
        [
            answer(base.iloc[0], "reference", C3="1"),
            answer(base.iloc[1], "reference"),
            answer(base.iloc[2], "reference", C5="null"),
        ]
    )[list(schema.COLUMNS)]
    out, rep = finalize.prism_final(pr, table, ref, seed=1, ratios=(0.7, 0.15, 0.15))
    assert out.set_index("item_id")["labels"].to_dict() == {
        "prism:P0:0": ["Health"],
        "prism:P0:1": [],
    }
    assert rep["excluded_not_assessable"] == 1  # never turned into a negative
    assert split.leaked_groups(out) == []
    bad = ref.copy()
    bad.loc[0, "severity"] = "not_applicable"
    with pytest.raises(finalize.FinalizeError, match="invalid reference"):
        finalize.prism_final(pr, table, bad, seed=1, ratios=(0.7, 0.15, 0.15))
