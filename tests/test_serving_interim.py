"""The interim model path end to end on synthetic data: tiny ONNX encoder → features →
train → generated policy → bundle → parity verify → served by the API. No real weights."""

import hashlib
import io
import json

import httpx
import numpy as np
import onnx
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from onnx import TensorProto, helper, numpy_helper
from PIL import Image

from ppc import guard
from ppc.api.main import create_app
from ppc.api.settings import Settings
from ppc.data import manifest
from ppc.data.finevip import CATEGORIES
from ppc.models import interim
from ppc.policy.schema import Policy
from ppc.serving import bundle
from ppc.serving.detector import ImageDetector
from ppc.serving.preprocess import CLIP_MEAN, CLIP_STD, preprocess


def tiny_encoder(folder):
    """pixel_values [N,3,224,224] → mean colour [N,3] → MatMul → embedding [N,8]."""
    folder.mkdir(parents=True, exist_ok=True)
    w = numpy_helper.from_array(
        np.random.default_rng(0).standard_normal((3, 8)).astype(np.float32), "W"
    )
    nodes = [
        helper.make_node("ReduceMean", ["pixel_values"], ["m"], axes=[2, 3], keepdims=0),
        helper.make_node("MatMul", ["m", "W"], ["embedding"]),
    ]
    g = helper.make_graph(
        nodes,
        "tiny",
        [helper.make_tensor_value_info("pixel_values", TensorProto.FLOAT, ["N", 3, 224, 224])],
        [helper.make_tensor_value_info("embedding", TensorProto.FLOAT, ["N", 8])],
        [w],
    )
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 8
    onnx.save(m, folder / "encoder.onnx")
    (folder / "encoder.json").write_text(
        json.dumps(
            {
                "arch": "tiny-test",
                "pretrained": "none",
                "image_size": 224,
                "mean": list(CLIP_MEAN),
                "std": list(CLIP_STD),
            }
        )
    )
    return folder


def png(rgb, size=(40, 30)) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(np.full((size[1], size[0], 3), rgb, np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    """Run the whole interim pipeline once on 90 synthetic images."""
    root = tmp_path_factory.mktemp("interim")
    cache, rows = root / "images", []
    rng = np.random.default_rng(1)
    for i in range(90):
        red = i % 2 == 0
        rgb = (
            int(200 + rng.integers(0, 50)) if red else int(rng.integers(0, 60)),
            int(rng.integers(0, 255)),
            int(rng.integers(0, 255)),
        )
        data = png(rgb)
        sha = hashlib.sha256(data).hexdigest()
        (cache / sha[:2]).mkdir(parents=True, exist_ok=True)
        (cache / sha[:2] / f"{sha}.png").write_bytes(data)
        labels = ["Minors-H"] if red else ["Public"]
        if i % 3 == 0:
            labels.append("Religious Beliefs-L")
        rows.append(
            {
                "item_id": f"finevip:{i}.png",
                "dataset": "finevip",
                "group_id": f"{i}.png",
                "post_id": None,
                "image_url": f"https://x/{i}.png",
                "image_sha256": sha,
                "caption": None,
                "unit": "image",
                "synthetic": False,
                "source_labels": labels,
                "labels": [],
                "split": "train" if i < 60 else ("val" if i < 84 else "test"),
            }
        )
    man = root / "finevip_fetched.parquet"
    manifest.write(pd.DataFrame(rows), man)
    enc = tiny_encoder(root / "encoder")
    feats = root / "features"
    f = interim.features(man, enc, cache, feats)
    policy_out = root / "rules.interim.yaml"
    t = interim.train(feats, man, interim_config(root), root / "train", policy_out)
    b = interim.make_bundle(enc, root / "train", root / "bundles")
    v = interim.verify(b, root / "train", feats, man, cache)
    return {
        "root": root,
        "features": f,
        "train": t,
        "bundle": b,
        "verify": v,
        "policy": policy_out,
        "images": cache,
    }


def interim_config(root):
    import shutil

    p = root / "finevip_policy.yaml"
    shutil.copy("configs/interim/finevip_policy.yaml", p)
    return p


def test_preprocess_shape_and_normalisation() -> None:
    x = preprocess(png((255, 255, 255), size=(300, 120)))
    assert x.shape == (3, 224, 224) and x.dtype == np.float32
    assert np.allclose(x[0, 0, 0], (1 - CLIP_MEAN[0]) / CLIP_STD[0], atol=1e-4)


def test_pipeline_never_reads_test_and_trains_all_categories(pipeline) -> None:
    assert pipeline["features"]["items"] == 84  # 60 train + 24 val; the 6 test rows are skipped
    assert pipeline["train"]["n_train"] == 60 and pipeline["train"]["n_val"] == 24
    assert set(pipeline["train"]["per_category"]) == set(CATEGORIES)
    minors = pipeline["train"]["per_category"]["Minors"]
    assert minors["val_ap"] > 0.9  # the tiny encoder sees the red channel: learnable
    assert minors["ece_after"] <= minors["ece_before"] + 1e-9 or minors["ece_after"] < 0.2


def test_generated_policy_is_valid_and_carries_validation_thresholds(pipeline) -> None:
    pol = Policy.load(pipeline["policy"])
    assert pol.status == "interim" and set(pol.categories) == set(CATEGORIES)
    th = json.loads((pipeline["root"] / "train" / "thresholds.json").read_text())
    minors = [r for r in pol.rules if r.category == "Minors" and r.action == "specific_warning"]
    assert minors[0].when.score_at_least == round(
        th["categories"]["Minors"]["chosen"]["threshold"], 2
    )
    assert "GENERATED" in pipeline["policy"].read_text().splitlines()[0]


def test_serve_path_reproduces_training_scores(pipeline) -> None:
    assert pipeline["verify"]["ok"] and pipeline["verify"]["max_abs_score_diff"] < 1e-3


def test_bundle_refuses_a_changed_file(pipeline, tmp_path) -> None:
    import shutil

    copy = tmp_path / "b"
    shutil.copytree(pipeline["bundle"], copy)
    with (copy / "head.npz").open("ab") as f:
        f.write(b"tampered")
    with pytest.raises(bundle.BundleError, match="hash mismatch"):
        ImageDetector(copy)


def test_fetch_from_blob_with_managed_identity(pipeline, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://identity.local/token")
    monkeypatch.setenv("IDENTITY_HEADER", "secret-header")
    monkeypatch.setenv("AZURE_CLIENT_ID", "client-123")
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if req.url.host == "identity.local":
            assert req.headers["X-IDENTITY-HEADER"] == "secret-header"
            assert req.url.params["client_id"] == "client-123"
            return httpx.Response(200, json={"access_token": "tok"})
        assert req.headers["Authorization"] == "Bearer tok"
        name = req.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=(pipeline["bundle"] / name).read_bytes())

    t = httpx.MockTransport(handler)
    out = bundle.fetch_blob("https://acct.blob.core.windows.net/models", "m1", tmp_path, t)
    assert bundle.verify(out)["name"] == pipeline["bundle"].name
    n = len(seen)
    bundle.fetch_blob("https://acct.blob.core.windows.net/models", "m1", tmp_path, t)
    assert len(seen) == n  # verified cache reused, nothing downloaded again


def test_api_serves_the_real_model(pipeline) -> None:
    app = create_app(
        Settings(model_dir=str(pipeline["bundle"]), policy_file=str(pipeline["policy"]))
    )
    c = TestClient(app)
    v = c.get("/version").json()
    assert v["detector"] == "model" and v["model"] == interim.NAME and v["variants"] == ["M1"]
    assert v["policy_version"] == "interim-0.1"
    r = c.post(
        "/analyze",
        files={"image": ("x.png", png((250, 10, 10)))},
        data={"caption": "", "variant": "M1"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["mock"] is False and body["model"] == interim.NAME and body["detector"] == "M1"
    assert any(f["category"] == "Minors" for f in body["findings"])
    assert all(f["evidence"] == "image" and f["rule_id"] for f in body["findings"])
    off = c.post(
        "/analyze",
        files={"image": ("x.png", png((250, 10, 10)))},
        data={"variant": "M1", "policy_on": "false"},
    ).json()
    assert off["policy_version"] == "off" and all(f["rule_id"] is None for f in off["findings"])


def test_api_refuses_variants_the_model_cannot_serve(pipeline) -> None:
    c = TestClient(
        create_app(Settings(model_dir=str(pipeline["bundle"]), policy_file=str(pipeline["policy"])))
    )
    r = c.post("/analyze", files={"image": ("x.png", png((1, 2, 3)))}, data={"variant": "M4"})
    assert r.status_code == 409 and "labels-v1" in r.json()["detail"]


def test_compare_reports_views_the_model_cannot_serve(pipeline) -> None:
    """D-072: the interim model serves image only; the other views say why, nothing is faked."""
    c = TestClient(
        create_app(Settings(model_dir=str(pipeline["bundle"]), policy_file=str(pipeline["policy"])))
    )
    r = c.post(
        "/analyze",
        files={"image": ("x.png", png((250, 10, 10)))},
        data={"variant": "M1", "compare": "true"},
    )
    assert r.status_code == 200
    views = {v["view"]: v for v in r.json()["comparison"]}
    assert views["image"]["available"] and views["image"]["detector"] == "M1"
    assert views["image"]["categories"] == r.json()["categories"]
    # The interim policy names the caption keyword baseline (D-095): the caption view is that
    # word list, labelled KW and never M2; the fusion view is still not served.
    assert views["caption"]["available"] and views["caption"]["detector"] == "KW"
    assert "not a trained model" in views["caption"]["reason"]
    combined = views["combined"]
    assert combined["available"] is False and "labels-v1" in combined["reason"]
    assert combined["categories"] == [] and combined["action"] is None


def test_api_refuses_to_start_with_a_mismatched_policy(pipeline) -> None:
    with pytest.raises(bundle.BundleError, match="categories differ"):
        create_app(
            Settings(model_dir=str(pipeline["bundle"]), policy_file="policy/rules.mock.yaml")
        )


def test_guard_still_locks_test(monkeypatch) -> None:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    with pytest.raises(guard.TestSplitLocked):
        guard.assert_split_allowed("test")
