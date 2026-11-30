import json

import pandas as pd
import pytest
import yaml

from ppc.data import finevip, manifest, prism


# ------------------------------------------------------------------ FineViP
def write_finevip(root, rows, urls, splits):
    (root / "splits").mkdir(parents=True)
    ann = pd.DataFrame(
        [{"image_id": i, **{lbl: int(lbl in on) for lbl in finevip.LABELS}} for i, on in rows]
    )
    ann.to_csv(root / "annotations.csv", index=False)
    pd.DataFrame(urls, columns=["image_id", "url"]).to_csv(root / "urls.csv", index=False)
    pd.DataFrame(splits, columns=["image_id", "split"]).to_csv(
        root / "splits" / "all_splits.csv", index=False
    )
    pd.DataFrame(
        [
            {
                "label_id": "public",
                "column_name": "Public",
                "display_name": "Public",
                "risk_level": "None",
                "category": "Public",
                "definition": "no cue",
                "examples": "",
                "special_cases": "",
            }
        ]
    ).to_csv(root / "label_definition.csv", index=False)


@pytest.fixture
def fv(tmp_path):
    root = tmp_path / "FineViP"
    write_finevip(
        root,
        rows=[
            ("a.jpg", ["Minors-H", "Sensitive Location-L"]),
            ("b.jpg", ["Public"]),
            ("c.jpg", ["Minors-H", "Minors-L", "Public"]),
            ("d.jpg", []),
        ],
        urls=[("a.jpg", "https://x/a.jpg"), ("b.jpg", "https://x/b.jpg")],
        splits=[("a.jpg", "train"), ("b.jpg", "train"), ("c.jpg", "val"), ("d.jpg", "test")],
    )
    return root


def test_finevip_build(fv, tmp_path) -> None:
    rep = finevip.build(fv, tmp_path / "m.parquet", tmp_path / "rep.json")
    df = manifest.read(tmp_path / "m.parquet")  # also verifies the recorded hash
    assert len(df) == 4 and set(df["unit"]) == {"image"} and not df["synthetic"].any()
    a = df.set_index("item_id").loc["finevip:a.jpg"]
    assert a["source_labels"] == ["Minors-H", "Sensitive Location-L"] and a["labels"] == []
    assert a["group_id"] == "a.jpg" and a["split"] == "train"
    assert df.set_index("item_id").loc["finevip:c.jpg", "image_url"] is pd.NA
    assert rep["images_without_url"] == 2
    assert set(rep["source"]["files_sha256"]) == {
        "annotations.csv",
        "urls.csv",
        "splits/all_splits.csv",
    }
    assert rep["per_split"]["test"] == {"images": 1, "with_url": 0}
    assert rep["public_and_concrete_label"] == 1
    assert rep["high_and_low_same_category"] == {"Minors": 1}
    assert rep["images_without_any_label"] == 1
    assert json.loads((tmp_path / "rep.json").read_text())["sha256"] == rep["sha256"]


def test_finevip_report_has_no_test_label_counts(fv) -> None:
    rep = finevip.quality_report(*finevip.load_tables(fv))
    assert set(rep["per_split"]["test"]) == {"images", "with_url"}


def test_finevip_rejects_wrong_columns(tmp_path) -> None:
    write_finevip(tmp_path, rows=[("a.jpg", [])], urls=[], splits=[("a.jpg", "train")])
    ann = pd.read_csv(tmp_path / "annotations.csv").rename(columns={"Minors-H": "Kids-H"})
    ann.to_csv(tmp_path / "annotations.csv", index=False)
    with pytest.raises(finevip.FineViPError, match="label columns"):
        finevip.load_tables(tmp_path)


def test_finevip_rejects_incomplete_split(tmp_path) -> None:
    write_finevip(
        tmp_path, rows=[("a.jpg", []), ("b.jpg", [])], urls=[], splits=[("a.jpg", "train")]
    )
    with pytest.raises(finevip.FineViPError, match="cover"):
        finevip.load_tables(tmp_path)


def test_finevip_missing_file(tmp_path) -> None:
    with pytest.raises(finevip.FineViPError, match=r"missing annotations\.csv"):
        finevip.load_tables(tmp_path)


def test_finevip_inventory(fv) -> None:
    inv = finevip.inventory(fv)
    assert list(inv.columns[:3]) == ["source_dataset", "source_label", "unit"]
    assert inv.iloc[0]["unit"] == "image"


# ------------------------------------------------------------------ PRISM
def prism_release(root, layout):
    (root / "images").mkdir(parents=True)
    for name in ("p1_a.jpg", "p1_b.jpg", "p2_a.jpg", "orphan.jpg"):
        (root / "images" / name).write_bytes(name.encode())
    attrs1 = {"occupation": "nurse", "location": {"city": "coastal"}, "religion": ""}
    attrs2 = {"occupation": "teacher"}
    posts1 = [
        {"id": "a", "text": "night shift again", "img": "images/p1_a.jpg"},
        {"id": "b", "text": "lazy sunday", "img": "images/p1_b.jpg"},
        {"id": "c", "text": "two pics", "img": ["images/p1_a.jpg", "images/p1_b.jpg"]},
        {"id": "d", "text": "no image", "img": None},
        {"id": "e", "text": "gone", "img": "images/missing.jpg"},
    ]
    posts2 = [{"id": "a", "text": "class trip", "img": "images/p2_a.jpg"}]
    if layout == "nested":
        data = [
            {"user": {"id": "P1"}, "attrs": attrs1, "posts": posts1},
            {"user": {"id": "P2"}, "attrs": attrs2, "posts": posts2},
        ]
        (root / "profiles.json").write_text(json.dumps(data))
        fields = {
            "profile_id": "user.id",
            "post_id": "id",
            "caption": "text",
            "image": "img",
            "attributes": "attrs",
        }
        cfg = {
            "layout": "nested",
            "records_glob": "*.json",
            "posts_field": "posts",
            "fields": fields,
        }
    else:
        lines = [
            {"uid": u, "attrs": at, **p}
            for u, at, ps in (("P1", attrs1, posts1), ("P2", attrs2, posts2))
            for p in ps
        ]
        (root / "posts.jsonl").write_text("\n".join(json.dumps(x) for x in lines))
        fields = {
            "profile_id": "uid",
            "post_id": "id",
            "caption": "text",
            "image": "img",
            "attributes": "attrs",
        }
        cfg = {"layout": "flat", "records_glob": "*.jsonl", "fields": fields}
    cfg_path = root.parent / f"prism_{layout}.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    return cfg_path


@pytest.mark.parametrize("layout", ["nested", "flat"])
def test_prism_build(tmp_path, layout) -> None:
    root = tmp_path / "PRISM"
    cfg = prism_release(root, layout)
    rep = prism.build(root, cfg, tmp_path / "m.parquet", tmp_path / "profiles.parquet")
    df = manifest.read(tmp_path / "m.parquet")
    assert sorted(df["item_id"]) == ["prism:P1:a", "prism:P1:b", "prism:P2:a"]
    assert set(df["unit"]) == {"profile"} and df["synthetic"].all()
    p1a = df.set_index("item_id").loc["prism:P1:a"]
    assert p1a["group_id"] == "P1" and p1a["source_labels"] == ["location", "occupation"]
    assert p1a["labels"] == [] and len(p1a["image_sha256"]) == 64
    assert rep["pairing"] == {
        "image_missing_on_disk": 1,
        "images_on_disk_unreferenced": 1,
        "multi_image_post_excluded": 1,
        "post_with_one_image": 3,
        "post_without_image": 1,
    }
    assert rep["profiles"] == 2 and rep["attribute_presence_profiles"]["occupation"] == 2
    prof = pd.read_parquet(tmp_path / "profiles.parquet").set_index("profile_id")
    assert json.loads(prof.loc["P1", "attributes_json"]) == {
        "location": '{"city": "coastal"}',
        "occupation": "nurse",
    }  # empty religion dropped


def test_prism_config_must_be_filled(tmp_path) -> None:
    with pytest.raises(prism.PrismError, match="fill in fields"):
        prism.load_config("configs/data/prism.yaml")


def test_prism_inspect_without_schema(tmp_path) -> None:
    root = tmp_path / "PRISM"
    prism_release(root, "nested")
    out = prism.inspect(root)
    assert out["files_by_suffix"][".jpg"] == 4
    assert out["image_folders"] == {"images": 4}
    sample = out["record_samples"]["profiles.json"][0]
    assert set(sample) == {"user", "attrs", "posts"}


def test_dotted_get() -> None:
    assert prism.get({"a": {"b": [{"c": 1}]}}, "a.b.0.c") == 1
    assert prism.get({"a": 1}, "a.x") is None
