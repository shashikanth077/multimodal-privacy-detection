"""Thesis figures drawn by code stay in step with their committed SVG."""

from __future__ import annotations

import importlib.util
from pathlib import Path

FIG = Path(__file__).resolve().parents[1] / "thesis" / "figures"


def test_fig1_svg_is_current() -> None:
    spec = importlib.util.spec_from_file_location("fig1", FIG / "fig1_inference_flow.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    svg = mod.build()
    assert svg == (FIG / "fig1-inference-flow.svg").read_text(encoding="utf-8"), (
        "regenerate: uv run python thesis/figures/fig1_inference_flow.py (and the PNG)"
    )
    for must in ("M1", "M2", "M3 late fusion", "M4 early fusion", "policy off", "frozen"):
        assert must in svg
    assert "region" not in svg and "span" not in svg  # the models give no evidence regions
