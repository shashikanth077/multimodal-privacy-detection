"""The label mapping table: every source label → target category (or excluded), with its unit.

One CSV row per (source_dataset, source_label). Rules enforced here, not by convention:
- a mapped row names its target category, a risk tier (low/high) and the source of that
  tier (e.g. "Tsaprazlis et al. (2026), PII tier");
- an excluded row gives a reason;
- a *profile*-level label (e.g. a PRISM attribute) may only be mapped with
  requires_post_evidence = true: it becomes a post label only if the post itself shows it.
  Copying profile targets onto every post would fabricate disclosures (CLAUDE.md, data rules).
- a target category has exactly one risk tier across all rows.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

FIELDS = [
    "source_dataset",
    "source_label",
    "unit",
    "decision",
    "target_category",
    "risk_tier",
    "tier_source",
    "requires_post_evidence",
    "reason",
]


class MappingRow(BaseModel):
    source_dataset: str
    source_label: str
    unit: Literal["image", "post", "profile"]
    decision: Literal["map", "exclude"]
    target_category: str | None = None
    risk_tier: Literal["low", "high"] | None = None
    tier_source: str | None = None
    requires_post_evidence: bool = False
    reason: str

    @field_validator("target_category", "risk_tier", "tier_source", mode="before")
    @classmethod
    def _blank_is_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("requires_post_evidence", mode="before")
    @classmethod
    def _parse_bool(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip().lower() in {"true", "1", "yes"}
        return v

    @model_validator(mode="after")
    def _rules(self) -> MappingRow:
        if not self.reason.strip():
            raise ValueError("every row needs a reason (why mapped, or why excluded)")
        if self.decision == "map":
            if not (self.target_category and self.risk_tier and self.tier_source):
                raise ValueError("a mapped row needs target_category, risk_tier and tier_source")
            if self.unit == "profile" and not self.requires_post_evidence:
                raise ValueError(
                    f"{self.source_dataset}:{self.source_label} is profile-level; map it only "
                    "with requires_post_evidence=true (never copy profile targets to posts)"
                )
        elif self.target_category or self.risk_tier:
            raise ValueError("an excluded row must not name a target category or tier")
        return self


class MappingTable:
    def __init__(self, rows: Iterable[MappingRow]):
        self.rows = list(rows)
        seen: set[tuple[str, str]] = set()
        tiers: dict[str, str] = {}
        for r in self.rows:
            key = (r.source_dataset, r.source_label)
            if key in seen:
                raise ValueError(f"duplicate mapping row {key}")
            seen.add(key)
            if r.decision == "map":
                assert r.target_category and r.risk_tier
                if tiers.setdefault(r.target_category, r.risk_tier) != r.risk_tier:
                    raise ValueError(f"category {r.target_category!r} has two risk tiers")
        self.tiers = tiers
        self._index = {(r.source_dataset, r.source_label): r for r in self.rows}

    @classmethod
    def load(cls, path: str | Path) -> MappingTable:
        with Path(path).open(newline="", encoding="utf-8") as f:
            return cls(MappingRow(**row) for row in csv.DictReader(f))

    @property
    def categories(self) -> list[str]:
        return sorted(self.tiers)

    def unmapped(self, dataset: str, source_labels: Iterable[str]) -> list[str]:
        """Source labels that have no row at all — must be empty before freezing."""
        return sorted({lbl for lbl in source_labels if (dataset, lbl) not in self._index})

    def apply(
        self, dataset: str, source_labels: Iterable[str], post_evidence: Iterable[str] = ()
    ) -> list[str]:
        """Target categories for one item.

        Profile-level rows only fire for labels listed in `post_evidence`, i.e. those a human
        (or the scenario author) confirmed the post itself discloses.
        """
        confirmed = set(post_evidence)
        out: set[str] = set()
        for lbl in source_labels:
            row = self._index.get((dataset, lbl))
            if row is None:
                raise KeyError(f"no mapping row for {dataset}:{lbl}")
            if row.decision != "map":
                continue
            if row.requires_post_evidence and lbl not in confirmed:
                continue
            assert row.target_category
            out.add(row.target_category)
        return sorted(out)


def write_template(path: str | Path, rows: Iterable[dict[str, str]] = ()) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", restval="")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- command line


def _source_labels(manifest_paths: Iterable[str | Path]) -> dict[tuple[str, str], str]:
    """(dataset, source_label) → unit, from raw manifests."""
    from ppc.data import manifest  # local import: keeps this module light for the API

    out: dict[tuple[str, str], str] = {}
    for p in manifest_paths:
        df = manifest.read(p)
        for ds, unit, labels in zip(df["dataset"], df["unit"], df["source_labels"], strict=True):
            for lbl in labels:
                out.setdefault((str(ds), str(lbl)), str(unit))
    return out


def scaffold(path: str | Path, manifest_paths: Iterable[str | Path]) -> int:
    """Append one row per source label that has no row yet (decision left empty to fill in).

    Never changes existing rows. Returns the number of rows added."""
    path = Path(path)
    with path.open(newline="", encoding="utf-8") as f:
        existing = list(csv.DictReader(f))
    have = {(r["source_dataset"], r["source_label"]) for r in existing}
    new = [
        {
            "source_dataset": ds,
            "source_label": lbl,
            "unit": unit,
            "decision": "",
            "reason": "",
            "requires_post_evidence": "true" if unit == "profile" else "false",
        }
        for (ds, lbl), unit in sorted(_source_labels(manifest_paths).items())
        if (ds, lbl) not in have
    ]
    write_template(path, [*existing, *new])
    return len(new)


def check(path: str | Path, manifest_paths: Iterable[str | Path]) -> dict:
    """Gate check for W5: table valid and every source label has a row."""
    problems: list[str] = []
    try:
        table = MappingTable.load(path)
    except ValueError as e:  # pydantic ValidationError is a ValueError
        return {"valid": False, "problems": [str(e).splitlines()[0] + " …"]}
    labels = _source_labels(manifest_paths)
    by_ds: dict[str, list[str]] = {}
    for ds, lbl in labels:
        by_ds.setdefault(ds, []).append(lbl)
    unmapped = {ds: table.unmapped(ds, lbls) for ds, lbls in by_ds.items()}
    for ds, missing in unmapped.items():
        if missing:
            problems.append(f"{ds}: {len(missing)} source labels without a row: {missing[:5]}")
    for r in table.rows:
        unit = labels.get((r.source_dataset, r.source_label))
        if unit and unit != r.unit:
            problems.append(
                f"{r.source_dataset}:{r.source_label} unit {r.unit!r} but data says {unit!r}"
            )
    return {
        "valid": not problems,
        "rows": len(table.rows),
        "mapped": sum(r.decision == "map" for r in table.rows),
        "excluded": sum(r.decision == "exclude" for r in table.rows),
        "categories": {c: table.tiers[c] for c in table.categories},
        "problems": problems,
    }


def main(argv: list[str] | None = None) -> None:
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Label mapping table: scaffold rows or check the gate")
    ap.add_argument("cmd", choices=["scaffold", "check"])
    ap.add_argument("manifests", nargs="+")
    ap.add_argument("--table", default="data/label_mapping.csv")
    a = ap.parse_args(argv)
    if a.cmd == "scaffold":
        n = scaffold(a.table, a.manifests)
        print(f"added {n} rows to {a.table}; fill in decision, target, tier, source and reason")
        return
    res = check(a.table, a.manifests)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    raise SystemExit(0 if res["valid"] else 1)


if __name__ == "__main__":
    main()
