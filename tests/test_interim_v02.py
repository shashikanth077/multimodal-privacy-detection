"""Interim v0.2 (D-084): harmless-image list loader, share weighting and the warning cap in
threshold selection, extra negatives end to end, and the harmless-image audit. Synthetic only."""

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from ppc.data import benign, manifest
from ppc.models import interim
from ppc.policy import thresholds
from ppc.policy.schema import Policy
from test_serving_interim import png, tiny_encoder


# ---------------------------------------------------------------- loader
def write_csv(path, rows):
    pd.DataFrame(rows, columns=["id", "url", "split", "source", "label"]).to_csv(path, index=False)
    return path


def test_benign_loader_keeps_only_public_rows(tmp_path) -> None:
    csv = write_csv(
        tmp_path / "b.csv",
        [
            ["1", "https://x/1.jpg", "train", "privacyalert", "public"],
            ["2", "https://x/2.jpg", "val", "privacyalert", "Private"],
            ["3", "", "train", "privacyalert", "public"],
            ["4", "https://x/4.jpg", "test", "vispr", "PUBLIC"],
        ],
    )
    df, rep = benign.build(csv)
    assert list(df["item_id"]) == ["privacyalert:1", "vispr:4"]
    assert all(list(v) == ["Public"] for v in df["source_labels"])
    assert rep["dropped_not_public"] == 1 and rep["dropped_no_url"] == 1
    manifest.validate(df)


def test_benign_loader_refuses_unknown_source_and_missing_columns(tmp_path) -> None:
    with pytest.raises(ValueError, match="unknown source"):
        benign.build(
            write_csv(tmp_path / "a.csv", [["1", "https://x", "train", "flickr", "public"]])
        )
    (tmp_path / "c.csv").write_text("id,url\n1,https://x\n")
    with pytest.raises(ValueError, match="missing columns"):
        benign.build(tmp_path / "c.csv")


# ---------------------------------------------------------------- thresholds
def test_share_weights_give_the_stated_harmless_share() -> None:
    b = np.array([True] * 10 + [False] * 90)
    w = thresholds.share_weights(b, 0.5)
    assert w[b].sum() / w.sum() == pytest.approx(0.5)
    assert (w[~b] == 1).all()
    assert (thresholds.share_weights(b, None) == 1).all()
    with pytest.raises(ValueError):
        thresholds.share_weights(b, 1.0)


def test_cap_raises_the_threshold_until_harmless_images_pass() -> None:
    # positives score 0.6; harmless negatives 0.1..0.5 (uniform); expensive misses push low.
    y = np.array([1] * 20 + [0] * 50)
    p = np.concatenate([np.full(20, 0.6), np.linspace(0.1, 0.5, 50)])
    ben = np.array([False] * 20 + [True] * 50)
    free = thresholds.choose(y, p, c_miss=50, c_false=1)
    capped = thresholds.choose(y, p, c_miss=50, c_false=1, benign=ben, max_benign_rate=0.02)
    assert capped["cap_met"] and capped["benign_warning_rate"] <= 0.02
    assert capped["threshold"] >= free["threshold"]
    assert capped["recall"] == 1.0  # the positives at 0.6 still warn
    # impossible cap: falls back to the highest threshold and says so
    imp = thresholds.choose(y, np.full(70, 0.99), 1, 1, benign=ben, max_benign_rate=0.0)
    assert not imp["cap_met"] and imp["threshold"] == pytest.approx(0.95)


def test_review_band_respects_the_cap() -> None:
    y = np.array([1] * 10 + [0] * 10)
    p = np.concatenate([np.linspace(0.3, 0.9, 10), np.full(10, 0.35)])
    ben = np.array([False] * 10 + [True] * 10)
    assert thresholds.uncertain_band(y, p, 0.8, 1.0) == pytest.approx(0.3)
    assert thresholds.uncertain_band(y, p, 0.8, 1.0, benign=ben, max_benign_rate=0.0) is None


def test_cap_is_refused_on_a_too_small_harmless_sample() -> None:
    # 46 harmless rows and a 2% cap: 1/46 = 2.2% > 2%, so no harmless image could ever be
    # flagged. This is what pushed v0.2's Minors recall from 0.90 to 0.25 (D-086).
    n = 200
    df = pd.DataFrame(
        {
            "split": "val",
            "y_a": [1] * 100 + [0] * 100,
            "p_a": np.linspace(0, 1, n),
            "b": [False] * 154 + [True] * 46,
        }
    )
    with pytest.raises(thresholds.TooFewHarmless, match="allows no harmless image"):
        thresholds.run(df, {"a": "high"}, benign_col="b", max_benign_rate=0.02)
    with pytest.raises(thresholds.TooFewHarmless, match="at least 500"):
        thresholds.run(df, {"a": "high"}, benign_col="b", max_benign_rate=0.1, min_benign=500)
    ok = thresholds.run(df, {"a": "high"}, benign_col="b", max_benign_rate=0.1, min_benign=40)
    assert ok["harmless"]["min_benign"] == 40


def test_run_without_harmless_options_is_unchanged_and_needs_benign_col() -> None:
    rng = np.random.default_rng(3)
    df = pd.DataFrame(
        {"split": "val", "y_a": rng.integers(0, 2, 200), "p_a": rng.random(200), "b": False}
    )
    plain = thresholds.run(df, {"a": "high"})
    assert "harmless" not in plain and "cap_met" not in plain["categories"]["a"]["chosen"]
    with pytest.raises(ValueError, match="benign_col"):
        thresholds.run(df, {"a": "high"}, max_benign_rate=0.1)


# ---------------------------------------------------------------- end to end
def _img(cache, rgb):
    data = png(rgb)
    sha = hashlib.sha256(data).hexdigest()
    (cache / sha[:2]).mkdir(parents=True, exist_ok=True)
    (cache / sha[:2] / f"{sha}.png").write_bytes(data)
    return sha


def _row(item, dataset, sha, labels, split):
    return {
        "item_id": item,
        "dataset": dataset,
        "group_id": item,
        "post_id": None,
        "image_url": f"https://x/{item}.png",
        "image_sha256": sha,
        "caption": None,
        "unit": "image",
        "synthetic": False,
        "source_labels": labels,
        "labels": [],
        "split": split,
    }


@pytest.fixture(scope="module")
def v02(tmp_path_factory):
    root = tmp_path_factory.mktemp("v02")
    cache, rng = root / "images", np.random.default_rng(1)
    fv, first_sha = [], None
    for i in range(90):
        red = i % 2 == 0
        rgb = (
            int(200 + rng.integers(0, 50)) if red else int(rng.integers(0, 60)),
            int(rng.integers(0, 255)),
            int(rng.integers(0, 255)),
        )
        sha = _img(cache, rgb)
        first_sha = first_sha or sha
        split = "train" if i < 60 else ("val" if i < 84 else "test")
        fv.append(_row(f"finevip:{i}", "finevip", sha, ["Minors-H"] if red else ["Public"], split))
    man = root / "finevip.parquet"
    manifest.write(pd.DataFrame(fv), man)
    ex = []
    for i in range(60):
        sha = _img(cache, (int(rng.integers(0, 60)), 230, int(rng.integers(0, 60))))
        split = "train" if i < 30 else ("val" if i < 50 else "test")
        ex.append(_row(f"privacyalert:{i}", "privacyalert", sha, ["Public"], split))
    ex.append(_row("privacyalert:dup", "privacyalert", first_sha, ["Public"], "train"))
    extra = root / "benign.parquet"
    manifest.write(pd.DataFrame(ex), extra)
    cfg = root / "v02.yaml"
    cfg.write_text(
        "name: interim-test-v0.2\npolicy_version: interim-0.2\n"
        f"extra_negatives: [{extra}]\nharmless: {{target_share: 0.5, max_benign_rate: 0.1}}\n"
    )
    run = interim.load_config(cfg)
    enc = tiny_encoder(root / "encoder")
    feats, mans = root / "features", [man, *run["extra_negatives"]]
    f = interim.features(mans, enc, cache, feats)
    pol = root / "rules.yaml"
    t = interim.train(feats, mans, _policy_cfg(root), root / "train", pol, run)
    b = interim.make_bundle(enc, root / "train", root / "bundles")
    v = interim.verify(b, root / "train", feats, mans, cache)
    return {
        "root": root,
        "f": f,
        "t": t,
        "b": b,
        "v": v,
        "pol": pol,
        "man": man,
        "mans": mans,
        "enc": enc,
        "cache": cache,
    }


def _policy_cfg(root):
    import shutil

    p = root / "finevip_policy.yaml"
    shutil.copy("configs/interim/finevip_policy.yaml", p)
    return p


def test_features_add_extras_drop_duplicates_and_skip_test(v02) -> None:
    f = v02["f"]
    assert f["per_dataset_split"] == {
        "finevip/train": 60,
        "finevip/val": 24,
        "privacyalert/train": 30,
        "privacyalert/val": 20,
    }
    assert f["dropped_duplicate_extra_images"] == 1
    assert len(f["extra_manifests_sha256"]) == 1


def test_reuse_copies_earlier_embeddings_and_gives_identical_features(v02) -> None:
    root, enc, cache = v02["root"], v02["enc"], v02["cache"]
    base = interim.features([v02["man"]], enc, cache, root / "f01")  # FineViP only (v0.1)
    again = interim.features(v02["mans"], enc, cache, root / "f02", reuse=root / "f01")
    assert again["reused_items"] == base["items"] == 84
    assert np.allclose(
        np.load(root / "f02" / "embeddings.npy"), np.load(root / "features" / "embeddings.npy")
    )
    a = pd.read_parquet(root / "f02" / "items.parquet")
    b = pd.read_parquet(root / "features" / "items.parquet")
    assert a.equals(b)


def test_train_reports_finevip_metrics_and_respects_the_cap(v02) -> None:
    t = v02["t"]
    assert t["name"] == "interim-test-v0.2" and t["policy_version"] == "interim-0.2"
    assert t["n_train_extra_negatives"] == 30 and t["n_val_finevip"] == 24 and t["n_val"] == 44
    assert "weighted to a 0.5 share" in t["calibration"]
    th = json.loads((v02["root"] / "train" / "thresholds.json").read_text())
    assert th["harmless"] == {
        "n_benign": 32,
        "target_benign_share": 0.5,
        "max_benign_rate": 0.1,
        "min_benign": None,
    }
    harm = json.loads((v02["root"] / "train" / "harmless.json").read_text())
    for c, v in th["categories"].items():
        if v["chosen"]["cap_met"]:
            assert harm["per_category_fire_rate"][c] <= 0.1 + 1e-9, c
    assert set(harm["per_dataset"]) == {"finevip", "privacyalert"}
    assert harm["per_dataset"]["privacyalert"]["items"] == 20
    assert Policy.load(v02["pol"]).version == "interim-0.2"


def test_bundle_is_named_by_the_config_and_parity_holds(v02) -> None:
    assert v02["b"].name == "interim-test-v0.2"
    card = json.loads((v02["b"] / "model.json").read_text())
    assert "D-084" in card["data"] and card["harmless_summary"]["benign_val_items"] == 32
    assert v02["v"]["ok"]


def test_extra_manifest_with_a_private_label_is_refused(v02, tmp_path) -> None:
    bad = manifest.read(v02["mans"][1])
    bad.loc[0, "source_labels"] = ["Minors-H"]
    p = tmp_path / "bad.parquet"
    manifest.write(bad, p)
    with pytest.raises(ValueError, match="labelled exactly"):
        interim.read_manifests([v02["man"], p])


def test_audit_reports_harmless_warning_rate_for_an_existing_run(v02, tmp_path) -> None:
    rep = interim.audit(v02["root"] / "train", v02["mans"], v02["pol"], tmp_path / "a.json")
    assert rep["benign_items"] == 32 and rep["policy_version"] == "interim-0.2"
    assert 0.0 <= rep["any_warning_rate"] <= 1.0
    assert json.loads((tmp_path / "a.json").read_text())["benign_items"] == 32


def test_audit_on_a_features_folder_matches_the_runs_own_scores(v02, tmp_path) -> None:
    # Re-scoring the run's own features must give exactly the saved validation scores, so a
    # model audited on another (larger) features folder is measured with the same formula.
    train_dir, feats = v02["root"] / "train", v02["root"] / "features"
    vs = interim.score_val(train_dir, feats, v02["mans"])
    saved = pd.read_parquet(train_dir / "val_scores.parquet")
    assert list(vs["item_id"]) == list(saved["item_id"])
    for c in interim.CATEGORIES:
        assert np.allclose(vs[f"p_{c}"], saved[f"p_{c}"], atol=1e-6)
    a = interim.audit(train_dir, v02["mans"], v02["pol"], tmp_path / "a.json")
    b = interim.audit(train_dir, v02["mans"], v02["pol"], tmp_path / "b.json", feat_dir=feats)
    assert b["scored_on"] == str(feats) and a["scored_on"] == "val_scores.parquet"
    assert a["any_warning_rate"] == b["any_warning_rate"]


def test_v03_config_only_loosens_the_cap() -> None:
    v2 = interim.load_config(interim.Path("configs/interim/v0.2.yaml"))
    v3 = interim.load_config(interim.Path("configs/interim/v0.3.yaml"))
    assert v3["harmless"] == {**v2["harmless"], "max_benign_rate": 0.05}
    assert v3["extra_negatives"] == v2["extra_negatives"]
    assert v3["name"] != v2["name"] and v3["policy_version"] != v2["policy_version"]


def test_v04_v05_change_only_the_harmless_share() -> None:
    v3 = interim.load_config(interim.Path("configs/interim/v0.3.yaml"))
    for v, share in (("v0.4", 0.25), ("v0.5", None)):
        run = interim.load_config(interim.Path(f"configs/interim/{v}.yaml"))
        assert run["harmless"] == {**v3["harmless"], "target_share": share}
        assert run["extra_negatives"] == v3["extra_negatives"]
        assert run["name"].endswith(v) and run["policy_version"] == f"interim-{v[1:]}"


def test_interim_train_refuses_the_cap_below_min_items(v02, tmp_path) -> None:
    run = {**interim.load_config(None), "name": "x", "policy_version": "interim-x"}
    run["harmless"] = {"target_share": 0.5, "max_benign_rate": 0.1, "min_items": 500}
    feats = v02["root"] / "features"
    with pytest.raises(thresholds.TooFewHarmless):
        interim.train(
            feats, v02["mans"], _policy_cfg(tmp_path), tmp_path / "t", tmp_path / "p.yaml", run
        )


def test_v01_config_reproduces_the_plain_rule() -> None:
    run = interim.load_config(interim.Path("configs/interim/v0.1.yaml"))
    assert run["name"] == interim.NAME and run["extra_negatives"] == []
    assert run["harmless"] == {"target_share": None, "max_benign_rate": None, "min_items": None}
    v2 = interim.load_config(interim.CONFIG)
    assert v2["harmless"]["target_share"] == 0.5 and v2["extra_negatives"]
    assert v2["harmless"]["min_items"] == 500


WEIGHTS = (".npz", ".npy", ".pt", ".pth", ".onnx", ".safetensors", ".ckpt", ".pkl", ".joblib")


def test_no_model_weights_are_tracked_and_push_script_refuses_them() -> None:
    import subprocess

    tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split()
    assert [f for f in tracked if f.lower().endswith(WEIGHTS)] == []
    guard = interim.Path("colab/push_results.sh").read_text()
    for ext in ("npz", "npy", "pt", "onnx", "pkl", "joblib"):
        assert f"|{ext}|" in guard or f"|{ext})" in guard, ext
