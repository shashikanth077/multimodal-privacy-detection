"""M1-M4 end to end on synthetic posts and hand-made feature caches (no real data, no GPU):
train (search + seeds) -> calibrate (+ M3 late fusion) -> predict -> thresholds per model ->
Phase 5 evaluation on val. Also: the test split stays locked, all files hold the same posts,
heads are deterministic and survive save/load."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from ppc import guard
from ppc.data import manifest
from ppc.evaluation import run as evalrun
from ppc.features import cache
from ppc.models import calibrate, predict, train
from ppc.models import config as mconfig
from ppc.models.heads import Head, HeadConfig, pos_weights
from ppc.policy import thresholds

REPO = Path(__file__).resolve().parents[1]
# image -> Alpha, both -> Beta, caption -> "Gamma Two" (a name with a space, as in D-006)
CATS = {"Alpha": "high", "Beta": "high", "Gamma Two": "low"}


def _manifest(path: Path) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    rows = []
    persons = [f"person{i:03d}" for i in range(80)]
    split_of = {
        p: "train" if i < 56 else "val" if i < 68 else "test" for i, p in enumerate(persons)
    }
    for p in persons:
        for k in range(3):
            labels = [c for c in CATS if rng.random() < 0.35]
            rows.append(
                {
                    "item_id": f"{p}_post{k}",
                    "dataset": "prism",
                    "group_id": p,
                    "post_id": f"{p}_post{k}",
                    "image_url": f"https://example.org/{p}_{k}.jpg",
                    "image_sha256": None,
                    "caption": "synthetic caption",
                    "unit": "post",
                    "synthetic": True,
                    "source_labels": [],
                    "labels": labels,
                    "split": split_of[p],
                }
            )
    df = pd.DataFrame(rows)
    manifest.write(df, path)
    return df


def _features(df: pd.DataFrame, root: Path, manifest_path: Path, missing: str) -> dict:
    rng = np.random.default_rng(2)
    y = np.array([[c in lab for c in CATS] for lab in df["labels"]], dtype=float)
    sha = manifest.file_sha256(manifest_path)
    entries = {}
    # image sees Alpha and half of Beta; text sees Gamma and the other half of Beta
    for modality, name, w in (
        ("image", "dummy-image", np.array([2.0, 1.2, 0.0])),
        ("text", "dummy-text", np.array([0.0, 1.2, 2.0])),
    ):
        signal = y * w
        x = np.concatenate([signal, rng.normal(0, 1, (len(df), 13))], axis=1)
        x[:, :3] += rng.normal(0, 0.8, (len(df), 3))
        items = df[["item_id", "split"]]
        if modality == "text":  # one post without a caption feature -> dropped for ALL models
            keep = items["item_id"] != missing
            x, items = x[keep.to_numpy()], items[keep]
        k = cache.key(name, sha)
        cache.save(root, k, x, items, {"modality": modality, "manifest_sha256": sha})
        entries[name] = {"key": k}
    return {"entries": entries, "manifest_sha256": sha}


@pytest.fixture
def cfg(tmp_path: Path, monkeypatch) -> dict:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    mpath = tmp_path / "prism_final.parquet"
    df = _manifest(mpath)
    missing = df[df["split"] == "train"]["item_id"].iloc[0]
    summary = _features(df, tmp_path / "features", mpath, missing)
    (tmp_path / "summary.json").write_text(json.dumps(summary))
    (tmp_path / "encoders.yaml").write_text("image: dummy-image\ntext: dummy-text\n")
    with (tmp_path / "mapping.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "source_dataset",
                "source_label",
                "unit",
                "decision",
                "target_category",
                "risk_tier",
                "tier_source",
                "requires_post_evidence",
                "reason",
            ]
        )
        for c, t in CATS.items():
            w.writerow(["prism", c, "post", "map", c, t, "test", "false", "test"])
    overrides = [
        f"manifest={mpath}",
        f"features_summary={tmp_path / 'summary.json'}",
        f"features_root={tmp_path / 'features'}",
        f"encoders_config={tmp_path / 'encoders.yaml'}",
        f"mapping={tmp_path / 'mapping.csv'}",
        f"out={tmp_path / 'p2'}",
        f"checkpoints={tmp_path / 'ckpt'}",
        "seeds=[0,1]",
        "head.epochs=80",
        "head.batch_size=64",
        "search.hidden=[0,16]",
        "search.lr=[0.01]",
        "search.weight_decay=[0.0001]",
    ]
    c = mconfig.load(mconfig.BASE, overrides)
    c["_tmp"], c["_missing"] = tmp_path, missing
    return c


def _policy(path: Path) -> None:
    rules = []
    for i, (c, tier) in enumerate(CATS.items()):
        action = "request_review" if tier == "high" else "specific_warning"
        rules.append(
            {
                "id": f"R{i:02d}",
                "category": c,
                "risk": tier,
                "when": {"score_at_least": 0.5},
                "action": action,
                "reason": f"{c} may be visible.",
                "source": "test",
            }
        )
    path.write_text(
        yaml.safe_dump(
            {
                "version": "t",
                "status": "draft",
                "categories": CATS,
                "baseline": {"warn_at_least": 0.5},
                "rules": rules,
            }
        )
    )


def test_configs_in_repo_load() -> None:
    c = mconfig.load()
    assert list(c["models"]) == ["M1", "M2", "M3", "M4"]
    assert mconfig.head_models(c) == ["M1", "M2", "M4"]
    assert c["models"]["M4"]["inputs"] == ["image", "text"]
    assert c["models"]["M3"]["parts"] == ["M1", "M2"]
    assert len(c["seeds"]) >= 3  # rule 6


def test_overrides_are_typed_and_recorded() -> None:
    c = mconfig.load(overrides=["seeds=[7]", "head.patience=3"])
    assert c["seeds"] == [7] and c["head"]["patience"] == 3
    assert c["overrides"] == ["seeds=[7]", "head.patience=3"]
    with pytest.raises(ValueError):
        mconfig.apply_overrides({}, ["no-equals-sign"])


def test_head_is_deterministic_and_round_trips(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(120, 6))
    y = (x[:, :2] > 0).astype(int)
    hc = HeadConfig(hidden=8, lr=0.01, epochs=30, batch_size=32)
    a = Head(hc, 6, 2, seed=3).fit(x[:90], y[:90], x[90:], y[90:])
    b = Head(hc, 6, 2, seed=3).fit(x[:90], y[:90], x[90:], y[90:])
    assert np.array_equal(a.logits(x), b.logits(x))
    c = Head.load(a.save(tmp_path / "h.npz"))
    assert np.allclose(a.logits(x), c.logits(x)) and c.cfg == hc
    assert pos_weights(np.array([[1, 0], [0, 0], [0, 0], [0, 0]]), cap=2.0).tolist() == [2.0, 1.0]


def test_m1_to_m4_end_to_end(cfg: dict) -> None:
    tmp = cfg["_tmp"]
    res = train.run(cfg)
    assert set(res) == {"M1", "M2", "M4"}
    out = Path(cfg["out"])
    search = json.loads((out / "search" / "M4.json").read_text())
    assert len(search["settings"]) == 2 and search["selected"] in [
        s["setting"] for s in search["settings"]
    ]
    doc = json.loads((out / "train" / "M1_seed1.json").read_text())
    assert doc["provenance"]["git_sha"] and doc["overrides"] == cfg["overrides"]
    assert doc["dropped"] == {"no_image": 0, "no_text": 1}  # post without caption: dropped for all

    cal = calibrate.run(cfg)
    assert {"M1_seed0", "M3_seed1", "M4_seed1"} <= set(cal)
    m3 = json.loads((out / "calibration" / "M3_seed0.json").read_text())
    for c in CATS:
        assert 0.0 <= m3["categories"][c]["w_image"] <= 1.0
        assert m3["categories"][c]["chosen"] in ("average", "val_fitted")
    m1 = json.loads((out / "calibration" / "M1_seed0.json").read_text())
    assert m1["categories"]["Alpha"]["params"]["method"] in ("temperature", "isotonic")

    predict.run(cfg, ["val"])
    files = sorted((out / "scores" / "val").glob("*.parquet"))
    assert len(files) == 4 * 2
    frames = {f.stem: pd.read_parquet(f) for f in files}
    ids = frames["M1_seed0"]["id"].tolist()
    assert all(f["id"].tolist() == ids for f in frames.values())  # rule 2
    assert cfg["_missing"] not in ids and not any("test" in s for s in frames["M1_seed0"]["split"])
    assert {"pi_Alpha", "pt_Alpha"} <= set(frames["M3_seed0"])
    pooled = pd.read_parquet(out / "val_scores" / "M2.parquet")
    assert sorted(set(pooled["seed"])) == [0, 1] and len(pooled) == 2 * len(ids)
    prov = json.loads((out / "scores" / "val" / "PROVENANCE.json").read_text())
    assert prov["provenance"]["git_sha"] and prov["seeds"] == [0, 1]
    assert m3["manifest_sha256"] and m3["categories"]["Beta"]["cv_logloss"]

    ap = {
        m: train.macro_ap(
            frames[f"{m}_seed0"][[f"y_{c}" for c in CATS]].to_numpy(),
            frames[f"{m}_seed0"][[f"p_{c}" for c in CATS]].to_numpy(),
        )
        for m in ("M1", "M2", "M3", "M4")
    }
    assert min(ap["M3"], ap["M4"]) > max(ap["M1"], ap["M2"]), ap  # both views needed by design

    tdir = tmp / "thresholds"
    tdir.mkdir()
    for m in ("M1", "M2", "M3", "M4"):
        t = thresholds.run(pd.read_parquet(out / "val_scores" / f"{m}.parquet"), CATS)
        (tdir / f"{m}.json").write_text(json.dumps(t))
    _policy(tmp / "rules.yaml")
    ecfg = evalrun.load_config(REPO / "configs/eval/p5.yaml")
    ecfg.update(
        scores_dir=str(out / "scores"),
        thresholds_dir=str(tdir),
        policy=str(tmp / "rules.yaml"),
        out=str(tmp / "p5"),
        seeds=[0, 1],
    )
    ecfg["bootstrap"]["n_boot"] = 100
    # toy categories (Alpha, ...) have no keyword list; KW is tested in test_evaluation_p5
    ecfg["baselines"] = {}
    ev = evalrun.evaluate(ecfg, "val")
    assert ev["rehearsal"] and set(ev["by_source"]["prism"]["rq1"]) == {"M1", "M2", "M3", "M4"}
    assert ev["by_source"]["prism"]["rq3"] is None  # no human reference actions yet
    assert "M4 vs M3 · Alpha" in ev["by_source"]["prism"]["rq2_mcnemar"]

    # human reference actions for half the val posts (D-094b) -> RQ3 on those posts only
    labelled = ids[::2]
    acts = ["no_warning", "specific_warning", "request_review"]
    with (tmp / "reference.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "expected_action", "basis"])
        for k, i in enumerate(labelled):
            w.writerow([i, acts[k % 3], "agreed"])
    predict.run({**cfg, "action_reference": str(tmp / "reference.csv")}, ["val"])
    ev = evalrun.evaluate({**ecfg, "out": str(tmp / "p5b")}, "val")
    r3 = ev["by_source"]["prism"]["rq3"]
    assert r3["n"] == len(labelled) and "mcnemar_correct_action" in r3["on_minus_off"]
    assert r3["by_basis"]["double_annotated"]["n"] == len(labelled)


def test_scenarios_scored_but_never_tune(cfg: dict) -> None:
    tmp = cfg["_tmp"]
    train.run(cfg)
    calibrate.run(cfg)
    sdf = _manifest(tmp / "scen.parquet").assign(dataset="scenarios")
    sdf["item_id"] = "scenario_" + sdf["item_id"]
    sdf = sdf[sdf["split"] == "val"].head(9)
    manifest.write(sdf, tmp / "scen.parquet")
    summary = _features(sdf.reset_index(drop=True), tmp / "features", tmp / "scen.parquet", "-")
    (tmp / "scen_summary.json").write_text(json.dumps(summary))
    c = {**cfg, "score_also": [{"manifest": str(tmp / "scen.parquet"),
                                "features_summary": str(tmp / "scen_summary.json")}]}  # fmt: skip
    predict.run(c, ["val"])
    out = Path(cfg["out"])
    scores = pd.read_parquet(out / "scores" / "val" / "M3_seed0.parquet")
    assert (scores["source"] == "scenarios").sum() == 9
    assert "scenarios" not in set(pd.read_parquet(out / "val_scores" / "M3.parquet")["source"])


def test_test_split_locked_for_prediction(cfg: dict) -> None:
    with pytest.raises(guard.TestSplitLocked):
        predict.run(cfg, ["test"])


def test_test_features_get_their_own_cache_entry() -> None:
    # the train/val entry exists before the freeze; a test extraction must not be skipped
    assert cache.key("enc", "a" * 64, ["test"]) != cache.key("enc", "a" * 64, ["train", "val"])
    assert cache.key("enc", "a" * 64, ["train", "val"]) == cache.key("enc", "a" * 64)


def test_test_prediction_reads_the_test_feature_summary(cfg: dict, monkeypatch) -> None:
    train.run(cfg)
    calibrate.run(cfg)
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: True)  # after freeze
    with pytest.raises(KeyError, match="features_summary_test"):
        predict.run({**cfg, "features_summary_test": None}, ["test"])
    tmp = cfg["_tmp"]
    (tmp / "summary_test.json").write_text((tmp / "summary.json").read_text())
    predict.run({**cfg, "features_summary_test": str(tmp / "summary_test.json")}, ["test"])
    df = pd.read_parquet(Path(cfg["out"]) / "scores" / "test" / "M1_seed0.parquet")
    assert len(df) and set(df["split"]) == {"test"}
