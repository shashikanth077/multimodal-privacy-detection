"""Run configuration for the thesis detectors: one base file + one file per model (D-093).

  configs/train/base.yaml       data, features, seeds, search grid, calibration, outputs
  configs/model/encoders.yaml   image/text encoder names (D-030)
  configs/model/<m>.yaml        name (M1..M4), kind (head | late), inputs or parts

Overrides are Hydra-style `key=value` (dots for nesting, YAML values), e.g.
`seeds=[0] search.hidden=[0]`. Hydra itself is in the `research` extra and absent in CI, so the
same composition is done here in a few lines; the resolved config and every override are
saved with each result, which is what rule 6 needs.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
BASE = REPO / "configs/train/base.yaml"
MODELS = ("m1_image", "m2_text", "m3_late", "m4_early")


def _set(cfg: dict, dotted: str, value: object) -> None:
    node = cfg
    *parents, last = dotted.split(".")
    for p in parents:
        node = node.setdefault(p, {})
    node[last] = value


def apply_overrides(cfg: dict, overrides: Sequence[str]) -> dict:
    out = copy.deepcopy(cfg)
    for o in overrides:
        if "=" not in o:
            raise ValueError(f"override {o!r} is not key=value")
        k, v = o.split("=", 1)
        _set(out, k.strip(), yaml.safe_load(v))
    return out


def load(
    base: str | Path = BASE, overrides: Sequence[str] = (), models: Sequence[str] = MODELS
) -> dict:
    base = Path(base)
    cfg = yaml.safe_load(base.read_text(encoding="utf-8"))
    cfg = apply_overrides(cfg, overrides)
    model_dir = base.parent.parent / "model"
    enc_path = Path(cfg.get("encoders_config") or model_dir / "encoders.yaml")
    enc = yaml.safe_load(enc_path.read_text(encoding="utf-8"))
    cfg["encoders"] = {"image": enc["image"], "text": enc["text"]}
    cfg["models"] = {}
    for m in models:
        spec = yaml.safe_load((model_dir / f"{m}.yaml").read_text(encoding="utf-8"))
        cfg["models"][spec["name"]] = spec
    cfg["overrides"] = list(overrides)
    return cfg


def head_models(cfg: dict) -> list[str]:
    return [n for n, s in cfg["models"].items() if s["kind"] == "head"]


def late_models(cfg: dict) -> list[str]:
    return [n for n, s in cfg["models"].items() if s["kind"] == "late"]
