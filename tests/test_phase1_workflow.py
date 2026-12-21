import importlib.util
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from ppc.data import audit, finalize, manifest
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
# Annotation sheets, validation, reference and PRISM finalisation (schema post-labels-v2,
# D-096) are tested in tests/test_labels_v2.py.


# ------------------------------------------------------------------ finalize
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
