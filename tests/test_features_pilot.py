import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from ppc import guard
from ppc.data import manifest
from ppc.features import cache, encoders, extract
from ppc.models import pilot


def finevip_with_cache(tmp_path, n=60):
    img_cache = tmp_path / "images"
    rows = []
    for i in range(n):
        data = f"image-{i}".encode()
        sha = hashlib.sha256(data).hexdigest()
        (img_cache / sha[:2]).mkdir(parents=True, exist_ok=True)
        (img_cache / sha[:2] / f"{sha}.jpg").write_bytes(data)
        labels = (
            ["Minors-H"]
            if i % 3 == 0
            else (["Sensitive Location-L", "Minors-L"] if i % 3 == 1 else ["Public"])
        )
        split = "train" if i < 40 else ("val" if i < 52 else "test")
        rows.append(
            {
                "item_id": f"finevip:{i}.jpg",
                "dataset": "finevip",
                "group_id": f"{i}.jpg",
                "post_id": None,
                "image_url": f"https://x/{i}.jpg",
                "image_sha256": sha if i != 5 else None,
                "caption": None,
                "unit": "image",
                "synthetic": False,
                "source_labels": labels,
                "labels": [],
                "split": split,
            }
        )
    m = tmp_path / "finevip_fetched.parquet"
    manifest.write(pd.DataFrame(rows), m)
    return m, img_cache


def test_targets_collapse_high_low_and_drop_public() -> None:
    y = pilot.finevip_targets([["Minors-H", "Minors-L"], ["Public"], ["Religious Beliefs-L"]])
    assert y.shape == (3, 11)
    assert y[0].sum() == 1 and y[1].sum() == 0 and y[2].sum() == 1


def test_dummy_encoder_is_deterministic_and_normalised(tmp_path) -> None:
    enc = encoders.load("dummy-text")
    a, b = enc.encode(["hello", "world"]), enc.encode(["hello", "world"])
    assert np.array_equal(a, b) and np.allclose(np.linalg.norm(a, axis=1), 1)
    with pytest.raises(KeyError):
        encoders.load("gpt-vision")


def test_registry_pins_real_encoders() -> None:
    for name in ("clip-vit-b-32", "siglip-vit-b-16", "deberta-v3-base", "sbert-mpnet"):
        spec = encoders.REGISTRY[name]
        assert spec["backend"] in {"open_clip", "hf_mean", "sbert"}
        assert spec.get("pretrained") or spec.get("model")


def test_extract_then_pilot_end_to_end(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    m, img_cache = finevip_with_cache(tmp_path)
    root = tmp_path / "features"
    s = extract.extract(m, ["dummy-image"], ["train", "val"], root, img_cache)
    entry = s["entries"]["dummy-image"]
    assert entry["n"] == 51 and entry["missing"] == 1  # 52 train+val rows, one image not cached
    feats, items, meta = cache.load(root, entry["key"], m)
    assert feats.shape == (51, 16) and set(items["split"]) == {"train", "val"}
    assert meta["manifest_sha256"] == manifest.file_sha256(m)
    # second run is skipped (resumable)
    assert extract.extract(m, ["dummy-image"], ["train", "val"], root, img_cache)["entries"][
        "dummy-image"
    ]["skipped"]
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps(s))
    res = pilot.run(summary, m, root)
    e = res["encoders"]["dummy-image"]
    assert e["n_train"] == 40 - 1 and e["n_val"] == 12
    assert 0 <= e["val_macro_ap"] <= 1 and res["ranking_by_val_macro_ap"] == ["dummy-image"]
    assert "Public" not in res["categories"]


def test_extract_refuses_test_split_before_policy_freeze(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    m, img_cache = finevip_with_cache(tmp_path)
    with pytest.raises(guard.TestSplitLocked):
        extract.extract(m, ["dummy-image"], ["train", "test"], tmp_path / "f", img_cache)


def test_cache_rejects_changed_manifest(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    m, img_cache = finevip_with_cache(tmp_path)
    root = tmp_path / "f"
    k = extract.extract(m, ["dummy-image"], ["train"], root, img_cache)["entries"]["dummy-image"][
        "key"
    ]
    df = manifest.read(m)
    df.loc[0, "source_labels"] = ["Religious Beliefs-H"]
    manifest.write(df, m)
    with pytest.raises(ValueError, match="manifest changed"):
        cache.load(root, k, m)
    assert cache.key("dummy-image", manifest.file_sha256(m)) != k  # new content → new key
