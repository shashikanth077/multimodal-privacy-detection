"""Phase 5 evaluation on synthetic scores: bootstrap, calibration, the run's safety rules,
RQ1-RQ4 blocks and the table generator. No real data is used."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from ppc import guard
from ppc.evaluation import bootstrap, calibration, run, tables

CATS = ["health", "minors", "financial"]
POLICY = {
    "version": "t-1",
    "status": "draft",
    "categories": {"health": "high", "minors": "high", "financial": "low"},
    "baseline": {"warn_at_least": 0.5},
    "rules": [
        {
            "id": "T01",
            "category": "health",
            "risk": "high",
            "when": {"score_at_least": 0.6},
            "action": "specific_warning",
            "reason": "May reveal a health condition.",
            "source": "test",
        },
        {
            "id": "T02",
            "category": "health",
            "risk": "high",
            "when": {"score_at_least": 0.3, "score_below": 0.6},
            "action": "request_review",
            "reason": "Uncertain health signal: please review.",
            "source": "test",
        },
        {
            "id": "T03",
            "category": "minors",
            "risk": "high",
            "when": {"score_at_least": 0.5},
            "action": "request_review",
            "reason": "May show a child: please review.",
            "source": "test",
        },
        {
            "id": "T04",
            "category": "financial",
            "risk": "low",
            "when": {"score_at_least": 0.7},
            "action": "specific_warning",
            "reason": "May reveal financial details.",
            "source": "test",
        },
    ],
}
NOISE = {"M1": 0.45, "M2": 0.35, "M3": 0.25, "M4": 0.15}  # M4 best by construction


def make_scores(root: Path, split: str = "val", seeds=(0, 1)) -> None:
    rng = np.random.default_rng(7)
    n_groups, per = 40, 3
    groups = np.repeat([f"g{i:03d}" for i in range(n_groups)], per)
    n = len(groups)
    y = (rng.random((n, len(CATS))) < 0.3).astype(int)
    source = np.where(np.arange(n) < n // 2, "prism", "scenario")
    expected = np.where(
        y[:, :2].any(axis=1),
        "request_review",
        np.where(y[:, 2] == 1, "specific_warning", "no_warning"),
    )
    (root / split).mkdir(parents=True, exist_ok=True)
    for m, noise in NOISE.items():
        for s in seeds:
            r = np.random.default_rng(hash((m, s)) % 2**32)
            p = np.clip(0.2 + 0.6 * y + r.normal(0, noise, (n, len(CATS))), 0, 1)
            df = pd.DataFrame(
                {"id": [f"p{i:04d}" for i in range(n)], "group": groups, "split": split}
            )
            df["source"] = source
            df["expected_action"] = expected
            df["disagreement"] = np.arange(n) % 7 == 0
            for j, c in enumerate(CATS):
                df[f"y_{c}"] = y[:, j]
                df[f"p_{c}"] = p[:, j]
            df.sample(frac=1, random_state=s).to_parquet(root / split / f"{m}_seed{s}.parquet")
    kw = df.copy()  # rule-based baseline: binary scores, right on 60% of positives (D-095)
    for j, c in enumerate(CATS):
        kw[f"p_{c}"] = ((y[:, j] == 1) & (rng.random(n) < 0.6)) | (rng.random(n) < 0.05)
        kw[f"p_{c}"] = kw[f"p_{c}"].astype(float)
    kw.to_parquet(root / split / "KW_seed0.parquet")
    (root / split / "KW_PROVENANCE.json").write_text(json.dumps({"keywords_sha256": "abc"}))


@pytest.fixture
def setup(tmp_path: Path, monkeypatch):
    make_scores(tmp_path / "scores")
    pol = tmp_path / "rules.yaml"
    pol.write_text(yaml.safe_dump(POLICY))
    tdir = tmp_path / "thresholds"
    tdir.mkdir()
    for m in NOISE:
        doc = {
            "provenance": {"git_sha": "x"},
            "categories": {c: {"chosen": {"threshold": 0.5}} for c in CATS},
        }
        (tdir / f"{m}.json").write_text(json.dumps(doc))
    cfg = run.load_config(Path(__file__).resolve().parents[1] / "configs/eval/p5.yaml")
    cfg.update(
        scores_dir=str(tmp_path / "scores"),
        thresholds_dir=str(tdir),
        policy=str(pol),
        out=str(tmp_path / "p5"),
        seeds=[0, 1],
    )
    cfg["bootstrap"]["n_boot"] = 200
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    return cfg, tmp_path


# ------------------------------------------------------------------ bootstrap
def test_cluster_resamples_keep_groups_whole() -> None:
    groups = np.repeat(["a", "b", "c"], [1, 2, 3])
    for idx in bootstrap.resamples(groups, n_boot=50, seed=1):
        counts = pd.Series(groups[idx]).value_counts()
        for g, k in counts.items():
            assert k % {"a": 1, "b": 2, "c": 3}[g] == 0


def test_ci_brackets_the_estimate_and_is_reproducible() -> None:
    x = np.random.default_rng(0).normal(size=300)
    groups = np.arange(300)
    a = bootstrap.ci(lambda i: float(x[i].mean()), groups, n_boot=500, seed=3)
    b = bootstrap.ci(lambda i: float(x[i].mean()), groups, n_boot=500, seed=3)
    assert a == b
    assert a["low"] < a["estimate"] < a["high"]
    assert not a["unstable"]


def test_paired_difference() -> None:
    x = np.random.default_rng(0).normal(size=200)
    groups = np.arange(200)
    same = bootstrap.paired(lambda i: x[i].mean(), lambda i: x[i].mean(), groups, n_boot=200)
    assert same["difference"] == 0 and same["p_value"] == 1.0
    better = bootstrap.paired(
        lambda i: x[i].mean(), lambda i: x[i].mean() + 0.5, groups, n_boot=200
    )
    assert better["low"] > 0 and better["p_value"] == 0.0


def test_undefined_metric_is_flagged_not_zero() -> None:
    r = bootstrap.ci(lambda i: None, np.arange(10), n_boot=20)
    assert r["low"] is None and r["unstable"]


def test_holm() -> None:
    adj = bootstrap.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": None})
    assert adj == {"a": 0.03, "b": 0.06, "c": 0.06, "d": None}


# ------------------------------------------------------------------ calibration
def test_calibration_report() -> None:
    rng = np.random.default_rng(1)
    p = rng.random((5000, 2))
    y = (rng.random((5000, 2)) < p).astype(int)
    y[:, 1] = 0
    rep = calibration.report(y, p, ["a", "b"])
    assert rep["per_category"]["a"]["ece"] < 0.03
    assert rep["categories_without_positives"] == ["b"]
    assert sum(b["n"] for b in rep["per_category"]["a"]["bins"]) == 5000


# ------------------------------------------------------------------ run
def test_validation_rehearsal(setup) -> None:
    cfg, tmp = setup
    res = run.evaluate(cfg, "val")
    assert res["rehearsal"] and set(res["by_source"]) == {"prism", "scenario"}  # never pooled
    prism, scen = res["by_source"]["prism"], res["by_source"]["scenario"]
    f1 = {m: prism["rq1"][m]["macro_f1"]["estimate"] for m in NOISE}
    assert f1["M4"] > f1["M1"]
    assert prism["rq2"]["M4 - M1 · macro_f1"]["difference"] > 0
    assert all("p_holm" in v for v in prism["rq2"].values())
    assert scen["rq3"]["policy_on"]["agreement"]["estimate"] is not None
    assert 0 <= scen["rq3"]["policy_on"]["consistency_across_seeds"] <= 1
    assert scen["rq4"]["review_rate"]["estimate"] > 0
    assert "disagreement_subset" in prism["errors"]
    assert (tmp / "p5/val/DONE").exists()


def test_test_split_locked_before_any_file_is_read(setup) -> None:
    cfg, _ = setup
    cfg["scores_dir"] = "/nonexistent"
    with pytest.raises(guard.TestSplitLocked):
        run.evaluate(cfg, "test")


def test_test_run_needs_frozen_policy_and_runs_once(setup, monkeypatch) -> None:
    cfg, tmp = setup
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: True)
    with pytest.raises(run.EvaluationRefused, match="frozen"):
        run.evaluate(cfg, "test")
    Path(cfg["policy"]).write_text(yaml.safe_dump({**POLICY, "status": "frozen"}))
    make_scores(tmp / "scores", split="test")
    frozen = tmp / "policy-v1.0.sha256"  # the keyword list as hashed at the freeze (D-095)
    frozen.write_text("abc  policy/baselines/caption_keywords.yaml\n")
    cfg["baselines"]["KW"]["frozen_in"] = str(frozen)
    assert not run.evaluate(cfg, "test")["rehearsal"]
    with pytest.raises(run.EvaluationRefused, match="already evaluated"):
        run.evaluate(cfg, "test")
    again = run.evaluate(cfg, "test", rerun_reason="bug fix in metric, D-0xx")
    assert again["rerun_reason"].startswith("bug fix")


def test_files_must_hold_the_same_posts(setup) -> None:
    cfg, tmp = setup
    f = tmp / "scores/val/M2_seed1.parquet"
    pd.read_parquet(f).iloc[:-1].to_parquet(f)
    with pytest.raises(run.EvaluationRefused, match="rule 2"):
        run.evaluate(cfg, "val")


def test_split_column_must_match(setup) -> None:
    cfg, tmp = setup
    f = tmp / "scores/val/M1_seed0.parquet"
    df = pd.read_parquet(f)
    df.loc[0, "split"] = "train"
    df.to_parquet(f)
    with pytest.raises(run.EvaluationRefused, match="expected only split"):
        run.evaluate(cfg, "val")


# ------------------------------------------------------------------ tables
def test_tables_from_rehearsal_carry_the_banner(setup) -> None:
    cfg, tmp = setup
    run.evaluate(cfg, "val")
    m = tables.build(tmp / "p5", "val", tmp / "tables")
    md = (tmp / "tables/rq1_prism.md").read_text()
    assert tables.BANNER in md and "M4" in md and "[" in md
    tex = (tmp / "tables/rq3_scenario.tex").read_text()
    assert r"\begin{tabular}" in tex and "REHEARSAL" in tex
    assert m["rehearsal"] and (tmp / "tables/DONE").exists()


def test_keyword_baseline_has_its_own_block(setup) -> None:
    cfg, _ = setup
    res = run.evaluate(cfg, "val")
    prism = res["by_source"]["prism"]
    assert "KW" not in prism["rq1"] and list(res["baselines"]) == ["KW"]  # never an M row
    assert res["baselines"]["KW"]["keywords_sha256"] == "abc"  # provenance recorded
    kw = prism["baselines"]["KW"]
    assert "not a trained model" in kw["kind"]
    assert kw["macro_f1"]["estimate"] is not None
    assert 0 <= kw["false_warning_rate"]["estimate"] <= 1
    assert {"M2 - KW · macro_f1", "M4 - KW · high_risk_recall"} <= set(kw["differences"])
    assert all("p_holm" in v for v in kw["differences"].values())
    pc = kw["per_category"]["health"]
    assert pc["accuracy"] == (pc["tp"] + pc["tn"]) / (pc["tp"] + pc["fp"] + pc["fn"] + pc["tn"])
    assert isinstance(kw["false_matches"]["health"], list)
    m1 = prism["rq1"]["M1"]["per_category_per_seed"]["0"]["health"]
    assert {"accuracy", "false_positive_rate"} <= set(m1)


def test_baseline_must_hold_the_same_posts(setup) -> None:
    cfg, tmp = setup
    f = tmp / "scores/val/KW_seed0.parquet"
    pd.read_parquet(f).iloc[1:].to_parquet(f)
    with pytest.raises(run.EvaluationRefused, match="baseline KW"):
        run.evaluate(cfg, "val")


def test_tables_include_baseline_and_per_category(setup) -> None:
    cfg, tmp = setup
    run.evaluate(cfg, "val")
    tables.build(tmp / "p5", "val", tmp / "tables")
    text = (tmp / "tables/baseline_KW_prism.md").read_text()
    assert "not a trained model" in text and "CIs over posts" in text
    diff = (tmp / "tables/baseline_KW_differences_prism.md").read_text()
    assert "M2 - KW" in diff and "p (Holm)" in diff
    per = (tmp / "tables/per_category_prism.md").read_text()
    assert "KW (baseline)" in per and "Accuracy" in per


@pytest.mark.parametrize("thr", [0.0, 1.5])
def test_baseline_threshold_must_be_in_range(setup, thr) -> None:
    cfg, _ = setup
    cfg["baselines"]["KW"]["threshold"] = thr
    with pytest.raises(run.EvaluationRefused, match=r"\(0, 1\]"):
        run.evaluate(cfg, "val")


def test_missing_baseline_file_is_refused_before_scores_are_read(setup) -> None:
    cfg, tmp = setup
    (tmp / "scores/val/KW_PROVENANCE.json").unlink()
    with pytest.raises(run.EvaluationRefused, match=r"baseline\.keyword"):
        run.evaluate(cfg, "val")


def test_test_run_needs_the_frozen_keyword_list(setup, monkeypatch) -> None:
    cfg, tmp = setup
    make_scores(tmp / "scores", split="test")
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: True)
    pol = yaml.safe_load(Path(cfg["policy"]).read_text()) | {"status": "frozen"}
    Path(cfg["policy"]).write_text(yaml.safe_dump(pol))
    frozen = tmp / "policy-v1.0.sha256"
    cfg["baselines"]["KW"]["frozen_in"] = str(frozen)  # absolute path: REPO / abs == abs
    with pytest.raises(run.EvaluationRefused, match="not in the freeze record"):
        run.evaluate(cfg, "test")
    frozen.write_text("def  policy/baselines/caption_keywords.yaml\n")
    with pytest.raises(run.EvaluationRefused, match="differs from the frozen one"):
        run.evaluate(cfg, "test")
    frozen.write_text("abc  policy/baselines/caption_keywords.yaml\n")
    assert run.evaluate(cfg, "test")["baselines"]["KW"]["keywords_sha256"] == "abc"
