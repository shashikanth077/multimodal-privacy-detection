"""PrivacyAlert → benign.csv converter (D-087) on a synthetic archive; no network, no images."""

import io
import zipfile
from pathlib import Path

import httpx
import pandas as pd
import pytest
import yaml

from ppc.data import benign, privacyalert

CSV = (
    "photo_id,link,privacy,subset\n"
    "1,https://live.example/1.jpg,public,train\n"
    "2,https://live.example/2.jpg,private,train\n"
    "3,https://live.example/3.jpg,public,validation\n"
    "4,https://live.example/4.jpg,public,test\n"
    "5,https://live.example/5.jpg,undecidable,train\n"
)


def _zip(entries: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in entries.items():
            z.writestr(name, text)
    return buf.getvalue()


def _transport(body: bytes, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda req: httpx.Response(status, content=body))


@pytest.fixture
def release(tmp_path):
    rep = privacyalert.download(
        tmp_path / "pa", transport=_transport(_zip({"data/labels.csv": CSV, "README.txt": "x"}))
    )
    return tmp_path / "pa", rep


def _config(tmp_path, **over):
    cfg = yaml.safe_load(Path("configs/data/privacyalert.yaml").read_text())
    cfg["layout"] = "single"
    cfg["fields"] = {"id": "photo_id", "url": "link", "label": "privacy", "split": "subset"}
    cfg["public_values"] = ["public"]
    cfg["split_values"] = {"validation": "val"}
    for k, v in over.items():
        cfg[k] = v
    p = tmp_path / "pa.yaml"
    p.write_text(yaml.safe_dump(cfg))
    return p


def test_download_unpacks_and_records_the_hash(release) -> None:
    root, rep = release
    assert (root / "data" / "labels.csv").exists() and len(rep["sha256"]) == 64
    assert "data/labels.csv" in rep["files"]


def test_download_refuses_errors_and_unsafe_archives(tmp_path) -> None:
    with pytest.raises(SystemExit, match="HTTP 403"):
        privacyalert.download(tmp_path / "a", transport=_transport(b"no", 403))
    with pytest.raises(SystemExit, match="unsafe paths"):
        privacyalert.download(tmp_path / "b", transport=_transport(_zip({"../evil.csv": "x"})))


def test_inspect_shows_columns_and_short_value_lists(release) -> None:
    root, _ = release
    rep = privacyalert.inspect(root)
    t = rep["tables"]["data/labels.csv"]
    assert t["rows"] == 5 and set(t["columns"]) == {"photo_id", "link", "privacy", "subset"}
    assert t["columns"]["privacy"]["values"] == {"public": 3, "private": 1, "undecidable": 1}


def test_build_refuses_an_unfilled_config(release, tmp_path) -> None:
    root, _ = release
    cfg = yaml.safe_load(Path("configs/data/privacyalert.yaml").read_text())
    cfg["layout"] = "single"
    cfg["fields"] = {"id": None, "url": None, "label": None, "split": None}
    cfg["public_values"] = []
    p = tmp_path / "blank.yaml"
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(SystemExit, match="fill"):
        privacyalert.build(root, p)


def test_build_maps_labels_and_release_splits_then_feeds_benign(release, tmp_path) -> None:
    root, _ = release
    df, rep = privacyalert.build(root, _config(tmp_path))
    assert list(df["label"]) == ["public", "private", "public", "public", "private"]
    assert list(df["split"]) == ["train", "train", "val", "test", "train"]
    assert rep["public_per_split"] == {"train": 1, "val": 1, "test": 1}
    csv = tmp_path / "benign.csv"
    df.to_csv(csv, index=False)
    m, brep = benign.build(csv)
    assert list(m["item_id"]) == ["privacyalert:1", "privacyalert:3", "privacyalert:4"]
    assert brep["dropped_not_public"] == 2


def test_build_refuses_unmapped_split_values(release, tmp_path) -> None:
    root, _ = release
    with pytest.raises(SystemExit, match="unmapped split"):
        privacyalert.build(root, _config(tmp_path, split_values={}))


def test_fallback_split_is_deterministic_by_photo_id(release, tmp_path) -> None:
    root, _ = release
    cfg = _config(tmp_path)
    data = yaml.safe_load(cfg.read_text())
    data["fields"]["split"] = None
    cfg.write_text(yaml.safe_dump(data))
    a, rep = privacyalert.build(root, cfg)
    b, _ = privacyalert.build(root, cfg)
    assert list(a["split"]) == list(b["split"]) and set(a["split"]) <= {"train", "val", "test"}
    assert rep["split_source"].startswith("deterministic hash split")
    ids = pd.Series([str(i) for i in range(2000)])
    share = privacyalert._hash_split(ids, data["fallback_split"]).value_counts(normalize=True)
    assert abs(share["train"] - 0.8) < 0.04 and abs(share["val"] - 0.1) < 0.03


# ------------------------------------------------- the real release layout (separate files)
U = "https://live.staticflickr.com/65535/{}_ab12cd34ef_c.jpg"
LAB = "pa/Dataset_split/{}_with_labels_2classes.csv"
REAL = {
    LAB.format("train"): "Filename,privacy\n11,Public\n12,Private\n",
    LAB.format("val"): "Filename,privacy\n21,Public\n22,Public\n23,Private\n",
    LAB.format("test"): "Filename,privacy\n31,Public\n",
    "pa/ImFiles/train_urls.csv": f",rls\n{U.format(12)},\n{U.format(11)},\n",
    "pa/ImFiles/val_urls.csv": f",rls\n{U.format(21)},\n{U.format(23)},\n",  # 22 has no link
    "pa/ImFiles/test_urls.csv": f",rls\n{U.format(31)},\n",
    "__MACOSX/pa/Dataset_split/._val_with_labels_2classes.csv": "\x00junk",
    "pa/.DS_Store": "junk",
}


@pytest.fixture
def real(tmp_path):
    root = tmp_path / "real"
    privacyalert.download(root, transport=_transport(_zip(REAL)))
    return root


def test_separate_layout_joins_labels_and_links_on_the_photo_id(real) -> None:
    df, rep = privacyalert.build(real, Path("configs/data/privacyalert.yaml"))
    got = {r.id: (r.split, r.label, r.url) for r in df.itertuples()}
    assert got == {
        "11": ("train", "public", U.format(11)),
        "12": ("train", "private", U.format(12)),
        "21": ("val", "public", U.format(21)),
        "23": ("val", "private", U.format(23)),
    }
    assert rep["dropped_no_url"] == 1 and rep["public_per_split"]["val"] == 1


def test_separate_layout_never_opens_test_files_or_macos_debris(real, monkeypatch) -> None:
    opened = []
    orig = privacyalert._read
    monkeypatch.setattr(privacyalert, "_read", lambda p: opened.append(p.name) or orig(p))
    df, rep = privacyalert.build(real, Path("configs/data/privacyalert.yaml"))
    assert "test" not in set(df["split"])
    assert not any(n.startswith(("test_", "._")) or n == ".DS_Store" for n in opened)
    assert sorted(Path(f).name for f in rep["skipped_files_never_read"]) == [
        "test_urls.csv",
        "test_with_labels_2classes.csv",
    ]


def test_separate_layout_refuses_a_file_whose_split_is_unknown(real, tmp_path) -> None:
    cfg = yaml.safe_load(Path("configs/data/privacyalert.yaml").read_text())
    cfg["separate"]["split_from_filename"] = {"train": "train_", "test": "test_"}
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(SystemExit, match="cannot tell the split"):
        privacyalert.build(real, p)
