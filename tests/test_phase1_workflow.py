import importlib.util
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from ppc.data import audit, finalize, manifest, split
from ppc.labels import annotate
from ppc.labels.mapping import MappingRow, MappingTable, check, scaffold, write_template

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("freeze", REPO / "scripts" / "freeze.py")
fz = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fz)
TIER = "Tsaprazlis et al. (2026)"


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
                    "unit": "profile",
                    "synthetic": True,
                    "source_labels": ["occupation", "location"],
                    "labels": [],
                    "split": None,
                }
            )
    return pd.DataFrame(rows)


def finevip_df() -> pd.DataFrame:
    rows = []
    for i, (lbls, sp) in enumerate(
        [
            (["Minors-H"], "train"),
            (["Public"], "val"),
            (["Minors-L", "Sensitive Location-H"], "test"),
        ]
    ):
        rows.append(
            {
                "item_id": f"finevip:{i}.jpg",
                "dataset": "finevip",
                "group_id": f"{i}.jpg",
                "post_id": None,
                "image_url": f"https://x/{i}.jpg",
                "image_sha256": None,
                "caption": None,
                "unit": "image",
                "synthetic": False,
                "source_labels": lbls,
                "labels": [],
                "split": sp,
            }
        )
    return pd.DataFrame(rows)


def table() -> MappingTable:
    def m(ds, lbl, unit, cat, tier, **kw):
        return MappingRow(
            source_dataset=ds,
            source_label=lbl,
            unit=unit,
            decision="map",
            target_category=cat,
            risk_tier=tier,
            tier_source=TIER,
            reason="maps safely",
            **kw,
        )

    return MappingTable(
        [
            m("finevip", "Minors-H", "image", "minors", "high"),
            m("finevip", "Minors-L", "image", "minors", "high"),
            m("finevip", "Sensitive Location-H", "image", "location", "high"),
            MappingRow(
                source_dataset="finevip",
                source_label="Public",
                unit="image",
                decision="exclude",
                reason="absence of privacy cues, not a category",
            ),
            m("prism", "occupation", "profile", "occupation", "low", requires_post_evidence=True),
            m("prism", "location", "profile", "location", "high", requires_post_evidence=True),
        ]
    )


# ------------------------------------------------------------------ audit
def test_audit_hides_test_labels_and_counts_groups(tmp_path) -> None:
    fv = tmp_path / "fv.parquet"
    manifest.write(finevip_df(), fv)
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(4), pr)
    res = audit.audit([fv, pr])
    f = res["datasets"]["finevip"]
    assert set(f["source_label_counts"]) == {"train", "val"}  # no test label counts
    assert f["splits"]["test"] == {"items": 1, "groups": 1}
    p = res["datasets"]["prism"]
    assert p["groups"] == 4 and p["items_per_group"]["max"] == 3
    assert p["captions"]["present"] == 12 and "git_sha" in res["provenance"]


# ------------------------------------------------------------------ mapping CLI
def test_scaffold_adds_missing_rows_only(tmp_path) -> None:
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(2), pr)
    t = tmp_path / "map.csv"
    write_template(
        t,
        [
            {
                "source_dataset": "prism",
                "source_label": "location",
                "unit": "profile",
                "decision": "exclude",
                "reason": "kept as is",
            }
        ],
    )
    assert scaffold(t, [pr]) == 1
    df = pd.read_csv(t, dtype=str, keep_default_na=False)
    assert df.set_index("source_label").loc["location", "reason"] == "kept as is"
    assert df.set_index("source_label").loc["occupation", "requires_post_evidence"] == "true"
    assert scaffold(t, [pr]) == 0


def test_check_reports_unfilled_and_unmapped(tmp_path) -> None:
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(2), pr)
    t = tmp_path / "map.csv"
    write_template(t, [])
    scaffold(t, [pr])
    assert check(t, [pr])["valid"] is False  # empty decisions do not validate
    rows = [r.model_dump() for r in table().rows if r.source_dataset == "prism"]
    write_template(
        t,
        [
            {
                k: ("" if v is None else str(v).lower() if isinstance(v, bool) else v)
                for k, v in r.items()
            }
            for r in rows
        ],
    )
    res = check(t, [pr])
    assert res["valid"] and res["mapped"] == 2


# ------------------------------------------------------------------ annotation
def test_sheet_is_blind_and_shuffled(tmp_path) -> None:
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(5), pr)
    s = annotate.make_sheet([pr])
    assert list(s.columns) == annotate.COLUMNS and len(s) == 15
    assert "occupation" not in " ".join(s.astype(str).to_numpy().ravel())  # no profile hints
    assert s["item_id"].tolist() != sorted(s["item_id"])
    assert s.equals(annotate.make_sheet([pr]))  # same seed → same order


def filled(sheet: pd.DataFrame) -> pd.DataFrame:
    s = sheet.copy()
    for idx in s.index:
        if idx % 5 == 0:
            s.loc[idx, ["labels", "evidence"]] = ["occupation", "occupation=both"]
        if idx % 17 == 0:
            s.loc[idx, ["labels", "evidence"]] = ["location", "location=image"]
    return s


def test_validate_catches_missing_evidence_and_unknown_category(tmp_path) -> None:
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(3), pr)
    s = filled(annotate.make_sheet([pr]))
    assert annotate.validate(s, ["occupation", "location"])["problems"] == []
    s.loc[0, "evidence"] = ""
    s.loc[1, ["labels", "evidence"]] = ["faces", "faces=image"]
    probs = annotate.validate(s, ["occupation", "location"])["problems"]
    assert any("evidence" in p for p in probs) and any("unknown" in p for p in probs)


def test_stratified_sample_covers_rare_category_and_is_blank(tmp_path) -> None:
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(30), pr)
    a = filled(annotate.make_sheet([pr]))
    b = annotate.stratified_sample(a, n=20, per_category=3)
    assert len(b) == 20 and (b["labels"] == "").all()
    rare = set(a.loc[a["labels"] == "location", "item_id"])
    assert len(rare & set(b["item_id"])) >= 3  # guaranteed positives of the rare category


def test_pilot_sheets_same_posts_new_order_and_excluded_from_b(tmp_path) -> None:
    pr = tmp_path / "pr.parquet"
    manifest.write(prism_df(30), pr)
    sheet = annotate.make_sheet([pr])
    copies = annotate.pilot_sheets(sheet, n=12)
    assert set(copies) == set(annotate.PILOT_COPIES)
    ids = [list(df["item_id"]) for df in copies.values()]
    assert all(set(x) == set(ids[0]) and len(x) == 12 for x in ids)
    assert ids[0] != ids[2]  # the retest copy is reshuffled
    assert all((df[annotate.COLUMNS[3:]] == "").all().all() for df in copies.values())
    assert annotate.pilot_sheets(sheet, n=12)["pilot_a"].equals(copies["pilot_a"])  # seeded
    b = annotate.stratified_sample(filled(sheet), n=15, per_category=3, exclude=ids[0])
    assert not set(b["item_id"]) & set(ids[0])
    with pytest.raises(ValueError):
        annotate.pilot_sheets(sheet, n=0)


def test_reference_requires_adjudication(tmp_path) -> None:
    a = pd.DataFrame(
        [
            {
                "item_id": "x",
                "image": "",
                "caption": "",
                "labels": "occupation",
                "evidence": "occupation=both",
                "disagreement": "",
                "unsure": "",
                "notes": "",
            },
            {
                "item_id": "y",
                "image": "",
                "caption": "",
                "labels": "",
                "evidence": "",
                "disagreement": "",
                "unsure": "",
                "notes": "",
            },
        ]
    )
    b = a.copy()
    b.loc[0, ["labels", "evidence"]] = ["", ""]
    with pytest.raises(ValueError, match="not adjudicated"):
        annotate.reference(a, b, None)
    adj = a.iloc[[0]].copy()
    adj.loc[0, ["labels", "evidence"]] = ["", ""]
    ref, rep = annotate.reference(a, b, adj)
    assert rep == {"items": 2, "double_annotated": 2, "disagreements": 1, "adjudicated": 1}
    assert ref.set_index("item_id").loc["x", "labels"] == ""


# ------------------------------------------------------------------ finalize
def test_finalize_uses_post_evidence_not_profile_targets() -> None:
    t = table()
    pr = prism_df(30)
    ref = pd.DataFrame({"item_id": ["prism:P1:0", "prism:P2:1"], "labels": ["occupation", ""]})
    out = finalize.prism_final(pr, t, ref, seed=1, ratios=(0.7, 0.15, 0.15))
    assert len(out) == 2  # only annotated posts
    assert out.set_index("item_id")["labels"].to_dict() == {
        "prism:P1:0": ["occupation"],
        "prism:P2:1": [],
    }
    assert split.leaked_groups(out) == []
    fv = finalize.finevip_final(finevip_df(), t, require_image=True)
    assert fv.set_index("item_id").loc["finevip:2.jpg", "labels"] == ["location", "minors"]
    assert fv.set_index("item_id").loc["finevip:1.jpg", "labels"] == []


def test_finalize_refuses_unmapped_labels_and_reports_d020() -> None:
    t = table()
    bad = finevip_df()
    bad.loc[0, "source_labels"] = ["Religious Beliefs-H"]
    with pytest.raises(finalize.FinalizeError, match="without mapping"):
        finalize.finevip_final(bad, t, True)
    rep = finalize.report({"finevip": finalize.finevip_final(finevip_df(), t, True)}, t)
    assert "train" in rep["datasets"]["finevip"]["positives"]
    assert "test" not in rep["datasets"]["finevip"]["positives"]
    assert any("D-020" in w for w in rep["warnings"])


# ------------------------------------------------------------------ freeze
def test_freeze_and_verify(tmp_path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.csv").write_text("x\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
        cwd=tmp_path,
        check=True,
    )
    out = fz.freeze("labels", "v1", ["a.csv"], repo=tmp_path)
    assert out.read_text().endswith("  a.csv\n")
    assert "labels-v1" in (tmp_path / "data" / "FROZEN.md").read_text()
    assert fz.verify("data/frozen/labels-v1.sha256", repo=tmp_path) == []
    with pytest.raises(SystemExit, match="new version"):
        fz.freeze("labels", "v1", ["a.csv"], repo=tmp_path, allow_dirty=True)
    (tmp_path / "a.csv").write_text("changed\n")
    assert fz.verify("data/frozen/labels-v1.sha256", repo=tmp_path) == ["a.csv"]
    with pytest.raises(SystemExit, match="uncommitted"):
        fz.freeze("splits", "v1", ["a.csv"], repo=tmp_path)
