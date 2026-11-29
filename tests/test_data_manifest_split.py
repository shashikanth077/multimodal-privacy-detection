import pandas as pd
import pytest

from ppc.data import manifest, split


def make(n_people: int = 20, posts_each: int = 3) -> pd.DataFrame:
    rows = []
    for p in range(n_people):
        for k in range(posts_each):
            rows.append(
                {
                    "item_id": f"prism-{p}-{k}",
                    "dataset": "prism",
                    "group_id": f"person-{p}",
                    "post_id": f"{p}-{k}",
                    "image_url": f"https://example.org/{p}/{k}.jpg",
                    "image_sha256": None,
                    "caption": "a caption",
                    "unit": "post",
                    "synthetic": True,
                    "source_labels": ["b", "a"],
                    "labels": [],
                    "split": None,
                }
            )
    return pd.DataFrame(rows)


def test_write_is_deterministic_and_order_independent(tmp_path) -> None:
    df = make()
    h1 = manifest.write(df, tmp_path / "a.parquet")
    h2 = manifest.write(df.sample(frac=1, random_state=3), tmp_path / "b.parquet")
    assert h1 == h2


def test_read_verifies_recorded_hash(tmp_path) -> None:
    p = tmp_path / "m.parquet"
    manifest.write(make(), p)
    manifest.record_hash(p)
    assert len(manifest.read(p)) == 60
    manifest.write(make(n_people=21), p)  # silently changed after freezing
    with pytest.raises(manifest.ManifestError, match="hash mismatch"):
        manifest.read(p)


def test_validate_rejects_bad_unit_and_duplicates() -> None:
    df = make()
    df.loc[0, "unit"] = "account"
    with pytest.raises(manifest.ManifestError, match="unit"):
        manifest.validate(df)
    df = make()
    df.loc[1, "item_id"] = df.loc[0, "item_id"]
    with pytest.raises(manifest.ManifestError, match="unique"):
        manifest.validate(df)


def test_group_split_has_no_leakage_and_is_reproducible() -> None:
    df = make(n_people=100)
    a = split.assign(df, seed=7)
    b = split.assign(df.sample(frac=1, random_state=1), seed=7)
    assert split.leaked_groups(a) == []
    assert a.set_index("item_id")["split"].equals(b.set_index("item_id")["split"].loc[a["item_id"]])
    groups = split.summary(a)
    assert groups["train"]["groups"] == 70 and groups["val"]["groups"] == 15
    assert groups["test"]["groups"] == 15


def test_different_seed_gives_different_split() -> None:
    df = make(n_people=100)
    assert not split.assign(df, 1)["split"].equals(split.assign(df, 2)["split"])


def test_leakage_detected() -> None:
    df = split.assign(make(), seed=1)
    df.loc[0, "split"] = "test" if df.loc[0, "split"] != "test" else "train"
    assert split.leaked_groups(df) == ["person-0"]


def test_bad_ratios_rejected() -> None:
    with pytest.raises(ValueError):
        split.assign(make(), seed=1, ratios=(0.8, 0.3, 0.1))
