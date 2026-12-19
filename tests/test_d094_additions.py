"""D-094 additions: Krippendorff's alpha, exact McNemar, human action labels, policy
scenarios, near-duplicate audit, licence table, baseline encoders, reference check."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from ppc.data import audit, manifest, neardup
from ppc.evaluation import bootstrap
from ppc.features import encoders
from ppc.labels import actions, agreement
from ppc.policy import scenarios
from ppc.thesis import refs

CATS = ["Health Condition", "Minors", "Personal Information"]


# ------------------------------------------------------------------ alpha
def test_alpha_matches_krippendorff_reference_example() -> None:
    # Krippendorff (2011), nominal example: 4 coders, 12 units, alpha = 0.743
    d = [[1, 1, None, 1], [2, 2, 3, 2], [3, 3, 3, 3], [3, 3, 3, 3], [2, 2, 2, 2],
         [1, 2, 3, 4], [4, 4, 4, 4], [1, 1, 2, 1], [2, 2, 2, 2], [None, 5, 5, 5],
         [None, None, 1, 1], [None, None, 3, None]]  # fmt: skip
    assert round(agreement.krippendorff_alpha(d), 3) == 0.743


def test_alpha_edge_cases_and_report() -> None:
    assert agreement.krippendorff_alpha([[1, 1], [1, 1]]) is None  # no variation
    assert agreement.krippendorff_alpha([[1], [None, 2]]) is None  # nothing pairable
    assert agreement.krippendorff_alpha([[0, 0], [1, 1], [0, 0], [1, 1]]) == 1.0
    a = {"p1": {"Minors"}, "p2": set(), "p3": {"Minors"}, "p4": set()}
    b = {"p1": {"Minors"}, "p2": set(), "p3": set(), "p4": set()}
    res = agreement.per_category(a, b, ["Minors"])
    assert res["categories"]["Minors"]["alpha"] is not None and "mean_alpha" in res
    assert "kappa (D-016)" in res["gate_statistic"]


# ------------------------------------------------------------------ McNemar
def test_mcnemar_exact() -> None:
    a = np.array([1, 1, 1, 0, 0, 0, 0, 0, 0, 0], bool)
    b = np.array([1, 1, 1, 1, 1, 1, 1, 1, 1, 0], bool)  # 6 discordant, all favour B
    r = bootstrap.mcnemar(a, b)
    assert (r["a_wrong_b_right"], r["a_right_b_wrong"]) == (6, 0)
    assert r["p_value"] == pytest.approx(2 * 0.5**6)
    assert bootstrap.mcnemar(a, a)["p_value"] is None
    with pytest.raises(ValueError):
        bootstrap.mcnemar(a, b[:3])


# ------------------------------------------------------------------ action labels
def _write(path: Path, rows: list[tuple[str, str, str]]) -> Path:
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "image_url", "caption", "action", "reason"])
        for i, a, r in rows:
            w.writerow([i, "", "", a, r])
    return path


def _tiny_manifest(path: Path) -> None:
    df = pd.DataFrame(
        {
            "item_id": [f"p{i}" for i in range(6)], "dataset": "prism",
            "group_id": ["g1", "g1", "g2", "g2", "g3", "g3"], "post_id": None,
            "image_url": "x.jpg", "image_sha256": None, "caption": "hello", "unit": "post",
            "synthetic": True, "source_labels": [[]] * 6, "labels": [[]] * 6,
            "split": ["train", "train", "val", "val", "test", "test"],
        }
    )  # fmt: skip
    manifest.write(df, path)


def test_action_sheet_hides_split_and_scores(tmp_path: Path) -> None:
    _tiny_manifest(tmp_path / "m.parquet")
    n = actions.sheet(tmp_path / "m.parquet", tmp_path / "sheet.csv")
    header = (tmp_path / "sheet.csv").read_text().splitlines()[0].split(",")
    assert n == 6 and header == list(actions.SHEET_COLUMNS)
    assert not {"split", "labels", "score"} & set(header)


def test_action_workflow_agreement_conflicts_reference(tmp_path: Path) -> None:
    a = _write(
        tmp_path / "a.csv",
        [
            ("p1", "no_warning", ""),
            ("p2", "request_review", "child"),
            ("p3", "specific_warning", "health"),
            ("p4", "no_warning", ""),
        ],
    )
    b = _write(tmp_path / "b.csv", [("p1", "no_warning", ""), ("p2", "specific_warning", "face"),
                                    ("p3", "specific_warning", "health")])  # fmt: skip
    ra, rb = actions.read(a), actions.read(b)
    ag = actions.agreement(ra, rb)
    assert ag["n_items"] == 3 and ag["kappa"] is not None and ag["alpha"] is not None
    assert actions.conflicts(ra, rb, tmp_path / "conf.csv") == 1
    with pytest.raises(actions.ActionSheetError, match="not adjudicated"):
        actions.reference(ra, rb, {}, tmp_path / "ref.csv")
    adj = {"p2": {"action": "request_review", "reason": "child visible"}}
    res = actions.reference(ra, rb, adj, tmp_path / "ref.csv")
    assert res["basis"] == {"agreed": 2, "adjudicated": 1, "single_annotator": 1}
    assert actions.load_reference(tmp_path / "ref.csv")["p2"] == "request_review"


def test_action_sheet_validation(tmp_path: Path) -> None:
    with pytest.raises(actions.ActionSheetError, match="needs a reason"):
        actions.read(_write(tmp_path / "x.csv", [("p1", "request_review", "")]))
    with pytest.raises(actions.ActionSheetError, match="not one of"):
        actions.read(_write(tmp_path / "y.csv", [("p1", "mask", "blur")]))  # 5-action code only


# ------------------------------------------------------------------ scenarios
def test_scenario_plan_covers_every_cell() -> None:
    rows = scenarios.plan(CATS)
    assert len(rows) == len(CATS) * 4 * 2 + scenarios.N_HARMLESS
    assert {r["evidence"] for r in rows} == {*scenarios.EVIDENCE, "harmless"}
    assert {r["split"] for r in rows} == {"val", "test"}
    assert scenarios.plan(CATS) == rows  # seeded
    assert len(scenarios.plan([f"c{i}" for i in range(11)])) == 100  # D-006: 11 categories


def _filled(rows: list[dict]) -> list[dict]:
    acts = list(actions.ACTIONS)
    for k, r in enumerate(rows):
        r["caption"], r["image_description"] = "synthetic caption", "synthetic image"
        r["labels"] = r["category"]
        r["action_author"] = r["action_reviewer"] = acts[k % 3]
    return rows


def test_scenario_check_and_build(tmp_path: Path, monkeypatch) -> None:
    from ppc import guard

    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    rows = scenarios.plan(CATS)
    rep = scenarios.check(rows, CATS)
    assert not rep["ready"] and rep["n_issues"] > 0
    rows = _filled(rows)
    rows[0]["action_reviewer"] = (
        "request_review" if rows[0]["action_author"] != "request_review" else "no_warning"
    )
    assert "disagreement not adjudicated" in " ".join(scenarios.check(rows, CATS)["issues"])
    rows[0]["action_final"] = rows[0]["action_reviewer"]
    rep = scenarios.check(rows, CATS)
    assert rep["ready"] and set(rep["by_final_action"]) == set(actions.ACTIONS)
    out = scenarios.build(rows, CATS, tmp_path / "s.parquet", tmp_path / "ref.csv")
    df = manifest.read(tmp_path / "s.parquet")
    assert out["n_scenarios"] == len(rows) and set(df["dataset"]) == {"scenarios"}
    assert df["synthetic"].all()
    n_test = sum(r["split"] == "test" for r in rows)
    assert out["test_actions_held_until_policy_v1"] == n_test  # no policy-v1.0 tag here
    assert len(actions.load_reference(tmp_path / "ref.csv")) == len(rows) - n_test


def test_scenario_review_sheet_is_blind_to_the_author(tmp_path: Path) -> None:
    rows = _filled(scenarios.plan(CATS))
    scenarios.review_sheet(rows, tmp_path / "review.csv")
    review = scenarios.read(tmp_path / "review.csv")
    assert not {"action_author", "reason_author", "labels", "split"} & set(review[0])
    assert all(r["action_reviewer"] == "" for r in review)
    for r in review:
        r["action_reviewer"], r["reason_reviewer"] = "no_warning", "looks harmless"
    merged = scenarios.merge_review(rows, review)
    assert all(r["action_reviewer"] == "no_warning" for r in merged)
    with pytest.raises(ValueError, match="misses"):
        scenarios.merge_review(rows, review[:-1])


def test_scenario_images_are_git_ignored() -> None:
    import subprocess

    for f in ("data/scenarios/S001.jpg", "data/scenarios/img/S002.png"):
        r = subprocess.run(["git", "check-ignore", "-q", f], check=False)
        assert r.returncode == 0, f"{f} would be committed"


# ------------------------------------------------------------------ audit
def _img(path: Path, seed: int, noise: float = 0.0) -> None:
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 255, (32, 32, 3)).astype(float)
    base += np.random.default_rng(99).normal(0, noise, base.shape)
    Image.fromarray(np.clip(base, 0, 255).astype("uint8")).resize((128, 128)).save(path)


def test_dhash_pairs_are_exact_within_distance() -> None:
    rng = np.random.default_rng(0)
    hashes = [int(x) for x in rng.integers(0, 2**63, 300)]
    hashes.append(hashes[5] ^ 0b1011)  # 3 bits away from item 5
    found = neardup.pairs(hashes, 6)
    brute = [
        (i, j, neardup.distance(hashes[i], hashes[j]))
        for i in range(len(hashes)) for j in range(i + 1, len(hashes))
        if neardup.distance(hashes[i], hashes[j]) <= 6
    ]  # fmt: skip
    assert found == brute and (5, 300, 3) in found


def test_audit_near_duplicates_and_licences(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "imgs"
    root.mkdir()
    _img(root / "a.png", 1)
    _img(root / "a_copy.png", 1, noise=2.0)  # near-duplicate of a
    _img(root / "b.png", 2)
    df = pd.DataFrame(
        {
            "item_id": ["i1", "i2", "i3"], "dataset": "prism", "group_id": ["g1", "g2", "g3"],
            "post_id": None, "image_url": ["a.png", "a_copy.png", "b.png"], "image_sha256": None,
            "caption": None, "unit": "post", "synthetic": True, "source_labels": [[]] * 3,
            "labels": [[]] * 3, "split": ["train", "val", "train"],
        }
    )  # fmt: skip
    manifest.write(df, tmp_path / "m.parquet")
    lic = tmp_path / "lic.yaml"
    lic.write_text("prism: {licence: to_check, source: x}\n")
    monkeypatch.setattr(audit, "LICENCES", lic)
    res = audit.audit([tmp_path / "m.parquet"], image_cache=tmp_path / "none", image_root=root)
    nd = res["datasets"]["prism"]["images"]["near_duplicates"]
    assert nd["near_duplicate_pairs"] == 1 and nd["pairs_across_splits"] == 1
    assert res["licences"]["to_check"] == ["prism.licence"]


def test_repo_licence_table_lists_every_dataset() -> None:
    import yaml

    table = yaml.safe_load(Path("configs/data/licences.yaml").read_text())
    assert {"finevip", "prism", "privacyalert", "scenarios"} <= set(table)


# ------------------------------------------------------------------ encoders, references
def test_baseline_encoders_registered() -> None:
    assert encoders.load("resnet-50").modality == "image"
    assert encoders.load("roberta-base").modality == "text"


def test_reference_check(tmp_path: Path) -> None:
    bib = tmp_path / "r.bib"
    bib.write_text(
        "@article{a2024, year = {2024}, journal={J}}\n@inproceedings{b2015, year={2015}}\n"
        "@book{c2023, year = 2023}\n"
    )
    ch = tmp_path / "c.md"
    ch.write_text("As shown [@a2024; @b2015] and @zz9. <!-- [@ignored] --> mail x@y.org `@code`")
    r = refs.check(bib, [ch], today=date(2026, 12, 19))
    assert (r["entries"], r["recent"], r["journal_articles"]) == (3, 2, 1)
    assert r["uncited_entries"] == ["c2023"] and r["citations_without_entry"] == ["zz9"]
    assert not r["ok"] and len(r["gaps"]) == 3
