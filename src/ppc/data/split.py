"""Group-aware, order-independent train/val/test splits.

Every item of a group (a PRISM person, a FineViP image) lands in the same split, so a
model never sees a test person's other posts during training (CLAUDE.md rule 2). Groups
are ordered by SHA-256(seed:group_id), which makes the split independent of row order and
reproducible from the seed alone.

Run: uv run python -m ppc.data.split <in.parquet> <out.parquet> --seed 20261130
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence

import pandas as pd

from ppc.data import manifest

DEFAULT_RATIOS = (0.70, 0.15, 0.15)
SPLIT_NAMES = ("train", "val", "test")


def _rank(group_id: str, seed: int) -> str:
    return hashlib.sha256(f"{seed}:{group_id}".encode()).hexdigest()


def assign(df: pd.DataFrame, seed: int, ratios: Sequence[float] = DEFAULT_RATIOS) -> pd.DataFrame:
    """Return a copy with `split` set per group. Ratios are over groups, not rows."""
    if len(ratios) != 3 or abs(sum(ratios) - 1.0) > 1e-9 or min(ratios) <= 0:
        raise ValueError("ratios must be three positive numbers summing to 1")
    groups = sorted(df["group_id"].astype(str).unique(), key=lambda g: _rank(g, seed))
    n = len(groups)
    cut1 = round(n * ratios[0])
    cut2 = cut1 + round(n * ratios[1])
    split_of = {
        g: SPLIT_NAMES[0] if i < cut1 else SPLIT_NAMES[1] if i < cut2 else SPLIT_NAMES[2]
        for i, g in enumerate(groups)
    }
    out = df.copy()
    out["split"] = out["group_id"].astype(str).map(split_of).astype("string")
    return out


def leaked_groups(df: pd.DataFrame) -> list[str]:
    """Groups that appear in more than one split (must be empty)."""
    n_splits = df.groupby("group_id")["split"].nunique()
    return sorted(n_splits[n_splits > 1].index.astype(str))


def summary(df: pd.DataFrame) -> dict:
    """Counts per split — safe to report; reveals no test labels beyond totals."""
    out: dict = {}
    for name, part in df.groupby("split"):
        out[str(name)] = {"items": len(part), "groups": int(part["group_id"].nunique())}
    return out


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--ratios", type=float, nargs=3, default=DEFAULT_RATIOS)
    a = ap.parse_args(argv)
    df = assign(manifest.read(a.inp), a.seed, a.ratios)
    if leaked := leaked_groups(df):
        raise SystemExit(f"group leakage: {leaked[:5]}")
    sha = manifest.write(df, a.out)
    manifest.record_hash(a.out)
    print(json.dumps({"out": a.out, "sha256": sha, "seed": a.seed, **summary(df)}, indent=2))


if __name__ == "__main__":
    main()
