"""Inputs for the thesis detectors M1-M4: the same posts, splits, labels and features (rule 2).

One `Dataset` holds, for every post that has BOTH an image and a caption feature:
ids, group (person), split, source, the multi-hot target matrix over the frozen categories,
and the cached image / text features (ppc.features.cache, D-031). M1 reads only `x_image`,
M2 only `x_text`, M4 both; M3 combines M1 and M2. A post missing either modality is dropped
for every model, never for one model only, so no detector sees posts the others do not.

The split guard runs before anything is read (CLAUDE.md rule 1, D-038).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ppc import guard
from ppc.data import manifest
from ppc.features import cache


@dataclass
class Dataset:
    ids: np.ndarray
    groups: np.ndarray
    splits: np.ndarray
    source: np.ndarray
    y: np.ndarray  # (n, k) int8
    x_image: np.ndarray  # (n, d_img) float32
    x_text: np.ndarray  # (n, d_txt) float32
    categories: list[str]
    encoders: dict[str, str]  # modality -> encoder name
    feature_keys: dict[str, str]  # modality -> cache key
    manifest_sha256: str
    dropped: dict[str, int]

    def subset(self, split: str) -> Dataset:
        m = self.splits == split
        return Dataset(
            ids=self.ids[m],
            groups=self.groups[m],
            splits=self.splits[m],
            source=self.source[m],
            y=self.y[m],
            x_image=self.x_image[m],
            x_text=self.x_text[m],
            categories=self.categories,
            encoders=self.encoders,
            feature_keys=self.feature_keys,
            manifest_sha256=self.manifest_sha256,
            dropped=self.dropped,
        )

    def x(self, inputs: Sequence[str]) -> np.ndarray:
        parts = {"image": self.x_image, "text": self.x_text}
        return np.concatenate([parts[i] for i in inputs], axis=1)


def targets(labels: Sequence[Sequence[str]], categories: Sequence[str]) -> np.ndarray:
    idx = {c: j for j, c in enumerate(categories)}
    y = np.zeros((len(labels), len(categories)), dtype=np.int8)
    for i, row in enumerate(labels):
        for c in row:
            if c not in idx:
                raise ValueError(f"label {c!r} is not a frozen target category")
            y[i, idx[c]] = 1
    return y


def load(
    manifest_path: str | Path,
    summary_path: str | Path,
    encoders: dict[str, str],
    categories: Sequence[str],
    splits: Sequence[str] = ("train", "val"),
    root: Path = cache.ROOT,
) -> Dataset:
    """Join the final manifest with the cached features of the chosen image/text encoders."""
    for s in splits:
        guard.assert_split_allowed(s)
    df = manifest.read(manifest_path)
    df = df[df["split"].isin(list(splits))].set_index("item_id")
    summary = json.loads(Path(summary_path).read_text())
    feats: dict[str, pd.DataFrame] = {}
    keys: dict[str, str] = {}
    for modality, name in encoders.items():
        entry = summary["entries"].get(name)
        if entry is None:
            raise KeyError(f"encoder {name!r} not in {summary_path}; run features.extract")
        x, items, meta = cache.load(root, entry["key"], manifest_path)
        if meta["modality"] != modality:
            raise ValueError(f"{name} is a {meta['modality']} encoder, configured as {modality}")
        keys[modality] = entry["key"]
        feats[modality] = pd.DataFrame(x, index=items["item_id"].to_numpy())
    common = df.index
    for f in feats.values():
        common = common.intersection(f.index)
    common = common.sort_values()
    dropped = {"no_" + m: len(df.index.difference(f.index)) for m, f in feats.items()}
    rows = df.loc[common]
    src = rows["dataset"] if "dataset" in rows else pd.Series("prism", index=rows.index)
    return Dataset(
        ids=common.to_numpy().astype(str),
        groups=rows["group_id"].astype(str).to_numpy(),
        splits=rows["split"].astype(str).to_numpy(),
        source=src.astype(str).to_numpy(),
        y=targets(rows["labels"].tolist(), categories),
        x_image=feats["image"].loc[common].to_numpy(np.float32),
        x_text=feats["text"].loc[common].to_numpy(np.float32),
        categories=list(categories),
        encoders=dict(encoders),
        feature_keys=keys,
        manifest_sha256=manifest.file_sha256(manifest_path),
        dropped=dropped,
    )
