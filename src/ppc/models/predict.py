"""Calibrated scores of M1-M4 x seeds in the Phase 5 format — D-093, D-056.

  python -m ppc.models.predict --splits val    # now
  python -m ppc.models.predict --splits test   # only once tag policy-v1.0 exists (guard)

Writes <out>/scores/<split>/<M>_seed<k>.parquet with `id`, `group`, `split`, `source`, per
category `y_<cat>` and calibrated `p_<cat>`; M3 adds the image/caption parts `pi_<cat>` and
`pt_<cat>`; `expected_action` / `disagreement` are passed through when the manifest has them.
Every file holds the same posts (rule 2). For val it also writes the seed-mean scores per model,
<out>/val_scores/<M>.parquet: every seed's rows pooled (column `seed`), which
`ppc.policy.thresholds` reads, so thresholds are fitted on the same per-seed score
distribution they are applied to in Phase 5 (val only). PROVENANCE.json sits next to the
score files (commit, config overrides, manifest, encoders).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from ppc import guard, runtime
from ppc.data import manifest
from ppc.labels.mapping import MappingTable
from ppc.models import calibrate as mcal
from ppc.models import config as mconfig
from ppc.models import data as mdata
from ppc.models.heads import Head

PASS_THROUGH = ("expected_action", "disagreement")


def _frame(ds: mdata.Dataset, extra: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({"id": ds.ids, "group": ds.groups, "split": ds.splits, "source": ds.source})
    for col in PASS_THROUGH:
        if col in extra:
            df[col] = extra.loc[ds.ids, col].to_numpy()
    for j, c in enumerate(ds.categories):
        df[f"y_{c}"] = ds.y[:, j]
    return df


def scores_for_split(cfg: dict, split: str) -> dict[str, dict[int, pd.DataFrame]]:
    guard.assert_split_allowed(split)  # before anything is read (rule 1)
    cats = MappingTable.load(cfg["mapping"]).categories
    ds = mdata.load(
        cfg["manifest"],
        cfg["features_summary"],
        cfg["encoders"],
        cats,
        splits=(split,),
        root=Path(cfg["features_root"]),
    )
    extra = manifest.read(cfg["manifest"]).set_index("item_id")
    cal_dir = Path(cfg["out"]) / "calibration"
    p: dict[tuple[str, int], np.ndarray] = {}
    out: dict[str, dict[int, pd.DataFrame]] = {}
    for name in mconfig.head_models(cfg):
        spec = cfg["models"][name]
        out[name] = {}
        for seed in cfg["seeds"]:
            cal = json.loads((cal_dir / f"{name}_seed{seed}.json").read_text())
            if cal["manifest_sha256"] != ds.manifest_sha256:
                raise ValueError(f"{name} seed {seed}: calibrated on another manifest")
            head = Head.load(Path(cfg["checkpoints"]) / f"{name}_seed{seed}.npz")
            p[(name, seed)] = mcal.apply_all(cal, head.logits(ds.x(spec["inputs"])), cats)
            df = _frame(ds, extra)
            for j, c in enumerate(cats):
                df[f"p_{c}"] = p[(name, seed)][:, j]
            out[name][seed] = df
    for name in mconfig.late_models(cfg):
        a, b = cfg["models"][name]["parts"]
        out[name] = {}
        for seed in cfg["seeds"]:
            fus = json.loads((cal_dir / f"{name}_seed{seed}.json").read_text())
            df = _frame(ds, extra)
            for j, c in enumerate(cats):
                w = fus["categories"][c]["w_image"]
                pi, pt = p[(a, seed)][:, j], p[(b, seed)][:, j]
                df[f"p_{c}"] = w * pi + (1 - w) * pt
                df[f"pi_{c}"], df[f"pt_{c}"] = pi, pt
            out[name][seed] = df
    return {m: out[m] for m in cfg["models"]}  # config order M1..M4


def run(cfg: dict, splits: Sequence[str]) -> list[Path]:
    written = []
    root = Path(cfg["out"])
    for split in splits:
        res = scores_for_split(cfg, split)
        (root / "scores" / split).mkdir(parents=True, exist_ok=True)
        for name, seeds in res.items():
            for seed, df in seeds.items():
                path = root / "scores" / split / f"{name}_seed{seed}.parquet"
                df.to_parquet(path, index=False)
                written.append(path)
            if split == "val":
                # thresholds are applied to each seed's scores, so they are fitted on the
                # same distribution: all seeds' rows pooled (one row per post x seed)
                pooled = pd.concat(
                    [df.assign(seed=seed) for seed, df in seeds.items()], ignore_index=True
                )
                (root / "val_scores").mkdir(parents=True, exist_ok=True)
                path = root / "val_scores" / f"{name}.parquet"
                pooled.to_parquet(path, index=False)
                written.append(path)
        prov = {
            "split": split,
            "provenance": runtime.provenance(),
            "overrides": cfg["overrides"],
            "manifest": cfg["manifest"],
            "encoders": cfg["encoders"],
            "models": list(res),
            "seeds": cfg["seeds"],
        }
        (root / "scores" / split / "PROVENANCE.json").write_text(json.dumps(prov, indent=2) + "\n")
    return written


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(mconfig.BASE))
    ap.add_argument("--splits", nargs="+", default=["val"])
    ap.add_argument("overrides", nargs="*", help="key=value (Hydra style)")
    a = ap.parse_args(argv)
    if a.splits:  # key=value after a list option belongs to the overrides
        a.overrides += [x for x in a.splits if "=" in x]
        a.splits = [x for x in a.splits if "=" not in x] or None
    for p in run(mconfig.load(a.config, a.overrides), a.splits):
        print(p)


if __name__ == "__main__":
    main()
