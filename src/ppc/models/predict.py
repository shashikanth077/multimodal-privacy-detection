"""Calibrated scores of M1-M4 x seeds in the Phase 5 format — D-093, D-056.

  python -m ppc.models.predict --splits val    # now
  python -m ppc.models.predict --splits test   # only once tag policy-v1.0 exists (guard)

Writes <out>/scores/<split>/<M>_seed<k>.parquet with `id`, `group`, `split`, `source`, per
category `y_<cat>` and calibrated `p_<cat>`; M3 adds the image/caption parts `pi_<cat>` and
`pt_<cat>`; `expected_action` comes from the human action reference
(config `action_reference`, D-094b).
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
from ppc.labels import actions
from ppc.labels.mapping import MappingTable
from ppc.models import calibrate as mcal
from ppc.models import config as mconfig
from ppc.models import data as mdata
from ppc.models.heads import Head

PASS_THROUGH = ("expected_action", "action_basis", "disagreement")


def reference_columns(cfg: dict) -> pd.DataFrame:
    """Human reference actions (D-094b) as `expected_action`, indexed by item id; posts
    without one get NaN and are left out of RQ3. Never derived from the policy.
    `action_reference` is one CSV or a list (e.g. PRISM reference + scenario reference)."""
    paths = cfg.get("action_reference") or []
    paths = [paths] if isinstance(paths, str) else list(paths)
    ref: dict[str, str] = {}
    basis: dict[str, str] = {}
    for path in paths:
        if Path(path).exists():
            b = actions.load_basis(path)
            for k, v in actions.load_reference(path).items():
                if k in ref and ref[k] != v:
                    raise ValueError(f"{k}: two different reference actions")
                ref[k], basis[k] = v, b.get(k, "unknown")
    if not ref:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "expected_action": pd.Series(ref, dtype="object"),
            "action_basis": pd.Series(basis, dtype="object"),
        }
    )


def _frame(ds: mdata.Dataset, extra: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({"id": ds.ids, "group": ds.groups, "split": ds.splits, "source": ds.source})
    for col in PASS_THROUGH:
        if col in extra:
            df[col] = extra[col].reindex(ds.ids).to_numpy()
    for j, c in enumerate(ds.categories):
        df[f"y_{c}"] = ds.y[:, j]
    return df


def _score(
    cfg: dict, ds: mdata.Dataset, extra: pd.DataFrame, check_manifest: bool
) -> dict[str, dict[int, pd.DataFrame]]:
    cats = ds.categories
    cal_dir = Path(cfg["out"]) / "calibration"
    p: dict[tuple[str, int], np.ndarray] = {}
    out: dict[str, dict[int, pd.DataFrame]] = {}
    for name in mconfig.head_models(cfg):
        spec = cfg["models"][name]
        out[name] = {}
        for seed in cfg["seeds"]:
            cal = json.loads((cal_dir / f"{name}_seed{seed}.json").read_text())
            if check_manifest and cal["manifest_sha256"] != ds.manifest_sha256:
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
    return out


def scores_for_split(cfg: dict, split: str) -> dict[str, dict[int, pd.DataFrame]]:
    """Main manifest (the one the models were trained and calibrated on) plus any
    `score_also` sets (e.g. the D-094c scenarios), which are scored with the frozen models
    and calibrators but never used for training, calibration or thresholds."""
    guard.assert_split_allowed(split)  # before anything is read (rule 1)
    cats = MappingTable.load(cfg["mapping"]).categories
    extra = reference_columns(cfg)
    # test features live in their own cache entry and summary (features.test, after the freeze)
    sk = "features_summary_test" if split == "test" else "features_summary"
    if not cfg.get(sk):
        raise KeyError(f"config has no {sk}")
    sets = [(cfg["manifest"], cfg[sk], True)]
    for s in cfg.get("score_also") or []:
        if s.get(sk) and Path(s["manifest"]).exists() and Path(s[sk]).exists():
            sets.append((s["manifest"], s[sk], False))
        else:
            print(f"score_also: skipped {s['manifest']} (manifest or features not there yet)")
    parts: list[dict[str, dict[int, pd.DataFrame]]] = []
    for man, summary, is_main in sets:
        ds = mdata.load(
            man, summary, cfg["encoders"], cats, splits=(split,), root=Path(cfg["features_root"])
        )
        if len(ds.ids):
            parts.append(_score(cfg, ds, extra, check_manifest=is_main))
    out = {
        m: {s: pd.concat([pt[m][s] for pt in parts], ignore_index=True) for s in cfg["seeds"]}
        for m in cfg["models"]
    }
    for m in out:
        for df in out[m].values():
            if df["id"].duplicated().any():
                raise ValueError("an item id appears in two scored sets")
    return out  # config order M1..M4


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
                pooled = pooled[pooled["source"] != "scenarios"]  # scenarios never tune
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
