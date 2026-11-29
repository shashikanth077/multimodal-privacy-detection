"""Manifest schema, deterministic Parquet writing and SHA-256 verification.

A manifest is the only form in which data enters the repository: one row per item with
its URL, labels and split — never the image itself. Frozen manifests are verified against
recorded hashes at load time, so a changed split cannot go unnoticed (CLAUDE.md rule 1).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

UNITS = {"image", "post", "profile"}
SPLITS = {"train", "val", "test", None}

COLUMNS: dict[str, str] = {
    "item_id": "string",  # unique within the manifest
    "dataset": "string",  # finevip | prism | vispr | privacyalert | scenarios
    "group_id": "string",  # unit of splitting: person (PRISM) or image (FineViP)
    "post_id": "string",  # nullable for image-only datasets
    "image_url": "string",
    "image_sha256": "string",  # nullable until the image is fetched locally
    "caption": "string",  # nullable for image-only datasets
    "unit": "string",  # unit of the label: image | post | profile
    "synthetic": "bool",
    "source_labels": "object",  # list[str] as released by the dataset
    "labels": "object",  # list[str] target categories after mapping
    "split": "string",  # train | val | test (null before splitting)
}


class ManifestError(ValueError):
    """Raised when a manifest violates the schema or its recorded hash."""


def validate(df: pd.DataFrame) -> None:
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ManifestError(f"missing columns: {sorted(missing)}")
    if df["item_id"].isna().any() or df["item_id"].duplicated().any():
        raise ManifestError("item_id must be present and unique")
    if df["group_id"].isna().any():
        raise ManifestError("group_id must be present (person or image id)")
    bad_units = set(df["unit"].dropna()) - UNITS
    if bad_units or df["unit"].isna().any():
        raise ManifestError(f"unit must be one of {sorted(UNITS)}; got {sorted(bad_units)}")
    bad_splits = set(df["split"].dropna()) - {s for s in SPLITS if s}
    if bad_splits:
        raise ManifestError(f"unknown split values: {sorted(bad_splits)}")
    for col in ("source_labels", "labels"):
        if not df[col].map(lambda v: isinstance(v, list | tuple)).all():
            raise ManifestError(f"{col} must hold lists of strings")


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    out = df[list(COLUMNS)].copy()
    for col in ("source_labels", "labels"):
        out[col] = out[col].map(lambda v: sorted(map(str, v)))
    for col, dtype in COLUMNS.items():
        if dtype != "object":
            out[col] = out[col].astype(dtype)
    return out.sort_values("item_id", kind="stable").reset_index(drop=True)


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write(df: pd.DataFrame, path: str | Path) -> str:
    """Validate, sort by item_id and write Parquet deterministically. Returns its SHA-256."""
    validate(df)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _normalise(df).to_parquet(path, index=False, compression="zstd")
    return file_sha256(path)


def read(path: str | Path, expected_sha256: str | None = None) -> pd.DataFrame:
    """Read a manifest; if a hash is given (or recorded next to it), verify it first."""
    path = Path(path)
    sidecar = path.with_suffix(path.suffix + ".sha256")
    if expected_sha256 is None and sidecar.exists():
        expected_sha256 = sidecar.read_text().split()[0]
    if expected_sha256 is not None:
        actual = file_sha256(path)
        if actual != expected_sha256:
            raise ManifestError(
                f"{path} hash mismatch: expected {expected_sha256[:12]}…, got {actual[:12]}… "
                "(a frozen manifest changed — make a new version instead, see /freeze-artifact)"
            )
    df = pd.read_parquet(path)
    df["source_labels"] = df["source_labels"].map(list)
    df["labels"] = df["labels"].map(list)
    validate(df)
    return df


def record_hash(path: str | Path) -> Path:
    """Write `<manifest>.sha256` in `sha256sum` format so `sha256sum -c` can verify it."""
    path = Path(path)
    sidecar = path.with_suffix(path.suffix + ".sha256")
    sidecar.write_text(f"{file_sha256(path)}  {path.name}\n")
    return sidecar
