"""Pilot prevalence and power check (D-020, D-102) on synthetic sheets."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from ppc.labels import power, schema
from ppc.labels.schema import CATEGORIES


def _sheet(values: dict[str, list[str]], n: int) -> pd.DataFrame:
    rows = []
    for i in range(n):
        r = {c: "" for c in schema.COLUMNS}
        r.update(schema_version=schema.SCHEMA_VERSION, dataset_id="prism", post_id=f"p{i}")
        for c in CATEGORIES:
            r[c.column] = values.get(c.id, ["0"] * n)[i]
        rows.append(r)
    return pd.DataFrame(rows, columns=list(schema.COLUMNS))


def test_wilson_matches_known_values() -> None:
    lo, hi = power.wilson(8, 40)
    assert lo == pytest.approx(0.105, abs=1e-3) and hi == pytest.approx(0.3476, abs=1e-3)
    assert power.wilson(0, 0) is None
    assert power.wilson(0, 10)[0] == 0.0
    assert power.recall_halfwidth(0.5) is None
    assert power.recall_halfwidth(20) > power.recall_halfwidth(200)


def test_null_is_left_out_not_counted_as_negative() -> None:
    n = 10
    c3 = ["1", "1", "null", "null", "0", "0", "0", "0", "0", "0"]
    p = power.prevalence(_sheet({"C3": c3}, n))["categories"]["C3"]
    assert (p["positives"], p["assessable"], p["null"]) == (2, 8, 2)
    assert p["prevalence"] == 0.25


def test_unfinished_rows_are_ignored() -> None:
    df = _sheet({"C1": ["1"] * 4}, 4)
    df.loc[3, "C2_location"] = ""  # not finished
    assert power.prevalence(df)["n_done"] == 3


def test_projection_flags_rare_categories_conservatively(tmp_path: Path) -> None:
    n = 40
    a = _sheet({"C3": ["1"] * 8 + ["0"] * 32, "C4": ["1"] + ["0"] * 39}, n)
    b = _sheet({"C3": ["1"] * 6 + ["0"] * 34, "C4": ["1"] * 2 + ["0"] * 38}, n)
    tiers = {"Health": "high", "Financial Information": "low"}
    res = power.run({"pilot_a": a, "pilot_b": b}, 1534, [0.70, 0.15, 0.15], tiers)
    assert res["split_sizes"]["val"] == 230
    c3 = res["projection"]["C3"]
    assert c3["planning_prevalence"] == 0.15  # the lower of A (0.20) and B (0.15)
    assert c3["expected_positives"]["val"] == pytest.approx(34.5)
    assert not c3["below_min_val_positives"] and c3["tier"] == "high"
    assert c3["pessimistic_positives"]["val"] < c3["expected_positives"]["val"]
    assert res["projection"]["C4"]["below_min_val_positives"]
    assert "C4" in res["flagged"] and "C4" not in res["flagged_high_risk"]
    assert res["projection"]["C1"]["expected_positives"]["val"] == 0  # no positives at all
    assert "C1" in res["flagged"]


def test_cli_writes_json(tmp_path: Path) -> None:
    n = 20
    for name in ("a", "b"):
        schema.write(_sheet({"C5": ["1"] * 5 + ["0"] * 15}, n), tmp_path / f"{name}.csv")
    out = tmp_path / "power.json"
    power.main(
        [str(tmp_path / "a.csv"), str(tmp_path / "b.csv"), "--n-posts", "1000",
         "--tiers", str(tmp_path / "none.csv"), "--out", str(out)]
    )  # fmt: skip
    res = json.loads(out.read_text())
    assert res["projection"]["C5"]["expected_positives"]["val"] == 37.5
    assert res["basis"].startswith("pilot") and res["provenance"]["git_sha"]
    with pytest.raises(SystemExit):
        power.main([str(tmp_path / "a.csv")])  # neither --manifest nor --n-posts
