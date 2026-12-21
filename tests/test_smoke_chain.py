"""Synthetic end-to-end smoke test of the whole research chain (no real data, no GPU).

Features (train/val entry and a separate `__test` entry, as extracted on Colab/Kaggle) ->
train M1/M2/M4 -> calibrate (+ M3) -> predict val -> thresholds on val -> policy generated
from those thresholds -> P5 validation rehearsal -> the test split stays locked -> freeze
(tag + frozen policy) -> predict test -> P5 test -> tables. If any stage's input or output
format drifts, this test breaks in CI long before a GPU run would.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ppc import guard
from ppc.data import manifest
from ppc.evaluation import run as evalrun
from ppc.evaluation import tables
from ppc.features import cache
from ppc.models import calibrate, predict, train
from ppc.models import config as mconfig
from ppc.policy import generate, thresholds
from ppc.policy.schema import Policy
from test_models_m1_m4 import CATS, _manifest

REPO = Path(__file__).resolve().parents[1]
MODELS = ("M1", "M2", "M3", "M4")


def _features(df: pd.DataFrame, root: Path, sha: str, splits: list[str]) -> dict:
    """One cache entry per encoder for the given splits (the image sees Alpha and half of
    Beta, the caption Gamma and the other half: both views are needed by design)."""
    rng = np.random.default_rng(len(splits))
    sub = df[df["split"].isin(splits)].reset_index(drop=True)
    y = np.array([[c in lab for c in CATS] for lab in sub["labels"]], dtype=float)
    entries = {}
    for modality, name, w in (
        ("image", "dummy-image", np.array([2.0, 1.2, 0.0])),
        ("text", "dummy-text", np.array([0.0, 1.2, 2.0])),
    ):
        x = np.concatenate([y * w, rng.normal(0, 1, (len(sub), 13))], axis=1)
        x[:, :3] += rng.normal(0, 0.8, (len(sub), 3))
        k = cache.key(name, sha, splits)
        meta = {"modality": modality, "manifest_sha256": sha}
        cache.save(root, k, x, sub[["item_id", "split"]], meta)
        entries[name] = {"key": k}
    return {"entries": entries, "manifest_sha256": sha}


def _mapping(path: Path) -> None:
    head = "source_dataset,source_label,unit,decision,target_category,risk_tier,tier_source,"
    rows = [f"prism,{c},post,map,{c},{t},test,false,test" for c, t in CATS.items()]
    path.write_text(head + "requires_post_evidence,reason\n" + "\n".join(rows) + "\n")


@pytest.fixture
def chain(tmp_path: Path, monkeypatch) -> dict:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    mpath = tmp_path / "prism_final.parquet"
    df = _manifest(mpath)
    sha = manifest.file_sha256(mpath)
    feats = tmp_path / "features"
    for name, splits in (("summary", ["train", "val"]), ("summary_test", ["test"])):
        doc = _features(df, feats, sha, splits)
        (tmp_path / f"{name}.json").write_text(json.dumps(doc))
    (tmp_path / "encoders.yaml").write_text("image: dummy-image\ntext: dummy-text\n")
    _mapping(tmp_path / "mapping.csv")
    cfg = mconfig.load(
        mconfig.BASE,
        [
            f"manifest={mpath}",
            f"features_summary={tmp_path / 'summary.json'}",
            f"features_summary_test={tmp_path / 'summary_test.json'}",
            f"features_root={feats}",
            f"encoders_config={tmp_path / 'encoders.yaml'}",
            f"mapping={tmp_path / 'mapping.csv'}",
            f"out={tmp_path / 'p2'}",
            f"checkpoints={tmp_path / 'ckpt'}",
            "seeds=[0,1]",
            "head.epochs=60",
            "head.batch_size=64",
            "search.hidden=[16]",
            "search.lr=[0.01]",
            "search.weight_decay=[0.0001]",
        ],
    )
    cfg["_tmp"] = tmp_path
    return cfg


def _policy(thr: dict, path: Path, status: str) -> Policy:
    conf = {
        "categories": {c: {"tier": t, "reason": f"{c} may be visible."} for c, t in CATS.items()},
        "source": "smoke test thresholds (validation only)",
    }
    generate.write(generate.build(thr, conf, version="smoke-1", status=status), path, "# test\n")
    return Policy.load(path)


def test_whole_chain_val_then_test(chain: dict, monkeypatch) -> None:
    tmp, out = chain["_tmp"], Path(chain["out"])

    # P2: detectors on train/val only
    assert set(train.run(chain)) == {"M1", "M2", "M4"}
    calibrate.run(chain)
    predict.run(chain, ["val"])
    assert len(list((out / "scores" / "val").glob("*.parquet"))) == len(MODELS) * 2

    # P4: thresholds on validation scores, policy generated from them (no number by hand)
    tdir = tmp / "thresholds"
    tdir.mkdir()
    for m in MODELS:
        t = thresholds.run(pd.read_parquet(out / "val_scores" / f"{m}.parquet"), CATS)
        (tdir / f"{m}.json").write_text(json.dumps(t))
    m4 = json.loads((tdir / "M4.json").read_text())
    pol = _policy(m4, tmp / "rules.yaml", "draft")
    assert set(pol.categories) == set(CATS)
    warn = [r for r in pol.rules if r.action == "specific_warning"]
    chosen = {r.category: r.when.score_at_least for r in warn}
    for c in CATS:
        assert chosen[c] == round(m4["categories"][c]["chosen"]["threshold"], 2)

    # P5 rehearsal on validation
    ecfg = evalrun.load_config(REPO / "configs/eval/p5.yaml")
    ecfg.update(
        scores_dir=str(out / "scores"),
        thresholds_dir=str(tdir),
        policy=str(tmp / "rules.yaml"),
        out=str(tmp / "p5"),
        seeds=[0, 1],
        baselines={},  # toy categories have no keyword list; KW: test_evaluation_p5
    )
    ecfg["bootstrap"]["n_boot"] = 100
    ev = evalrun.evaluate(ecfg, "val")
    assert ev["rehearsal"] and set(ev["by_source"]["prism"]["rq1"]) == set(MODELS)
    assert tables.build(tmp / "p5", "val", tmp / "tables" / "val")["rehearsal"]

    # before the freeze nothing touches the test split
    with pytest.raises(guard.TestSplitLocked):
        predict.run(chain, ["test"])
    with pytest.raises(guard.TestSplitLocked):
        evalrun.evaluate(ecfg, "test")

    # freeze: tag policy-v1.0 exists and the policy is frozen
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: True)
    with pytest.raises(evalrun.EvaluationRefused):  # a draft policy is never used on test
        evalrun.evaluate(ecfg, "test")
    _policy(m4, tmp / "rules.yaml", "frozen")
    predict.run(chain, ["test"])
    test_ids = set(pd.read_parquet(out / "scores" / "test" / "M4_seed0.parquet")["id"])
    assert test_ids and all(int(i[6:9]) >= 68 for i in test_ids)  # test persons only
    with pytest.raises(ValueError, match="validation only"):  # thresholds never see test
        thresholds.run(pd.read_parquet(out / "scores" / "test" / "M4_seed0.parquet"), CATS)

    ev = evalrun.evaluate(ecfg, "test")
    assert not ev["rehearsal"] and ev["policy"]["status"] == "frozen"
    assert ev["by_source"]["prism"]["n_posts"] == len(test_ids)
    done = tables.build(tmp / "p5", "test", tmp / "tables" / "test")
    assert not done["rehearsal"] and "rq1_prism.md" in done["written"]
    with pytest.raises(evalrun.EvaluationRefused):  # the test split is evaluated once (D-057)
        evalrun.evaluate(ecfg, "test")
