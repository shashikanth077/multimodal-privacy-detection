"""Read-only views of committed results for the web app (GET /results, GET /datasets).

Rule 5: no number is typed by hand. Everything returned here is read from a file a script
wrote (results/…, the served model bundle's model.json); when a file does not exist yet the
section says `available: false` with the command that produces it, and the web app shows
"not available yet" instead of a number. Synthetic and real data stay separate: evaluation
results are returned per source exactly as ppc.evaluation.run wrote them (rule 7).

Never returned: item ids or error lists (P5 `errors`), local file paths, provenance beyond
timestamp / git SHA.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ppc.api.settings import REPO

EVAL_SPLITS = ("val", "test")
P5_COMMAND = "uv run python -m ppc.evaluation.run --config configs/eval/p5.yaml --split {split}"


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _prov(p: dict | None) -> dict | None:
    if not p:
        return None
    return {k: p.get(k) for k in ("timestamp_utc", "git_sha", "environment")}


def model_card(meta: dict | None) -> dict[str, Any]:
    """The served model's own validation metrics (from its verified bundle), or not available."""
    if not meta:
        return {"available": False, "reason": "the API serves the mock detector (no model)"}
    keep = (
        "name",
        "kind",
        "variants",
        "categories",
        "label_space",
        "data",
        "head",
        "calibration",
        "val_macro_ap",
        "per_category",
        "policy_version",
        "not_for",
    )
    card = {k: meta[k] for k in keep if k in meta}
    card["provenance"] = _prov(meta.get("training_provenance"))
    return {"available": True, **card}


def evaluation(split: str, root: Path = REPO) -> dict[str, Any]:
    res = _read(root / "results" / "p5" / split / "evaluation.json")
    if res is None:
        return {
            "available": False,
            "split": split,
            "reason": "no Phase 5 run on this split is committed yet",
            "command": P5_COMMAND.format(split=split),
        }
    by_source = {
        src: {k: v for k, v in block.items() if k != "errors"}
        for src, block in res.get("by_source", {}).items()
    }
    return {
        "available": True,
        "split": split,
        "rehearsal": res.get("rehearsal", split != "test"),
        "provenance": _prov(res.get("provenance")),
        "policy": res.get("policy"),
        "policy_model": res.get("policy_model"),
        "models": res.get("models", []),
        "seeds": res.get("seeds", []),
        "categories": res.get("categories", {}),
        "bootstrap": res.get("bootstrap"),
        "by_source": by_source,
    }


def results(meta: dict | None, root: Path = REPO) -> dict[str, Any]:
    return {
        "served_model": model_card(meta),
        "evaluation": {s: evaluation(s, root) for s in EVAL_SPLITS},
    }


def _finevip(r: dict) -> dict[str, Any]:
    return {
        "id": "finevip",
        "name": "FineViP",
        "available": True,
        "kind": "real (public research dataset)",
        "unit": "image",
        "split_by": "image (official FineViP splits)",
        "source": (r.get("source") or {}).get("repository"),
        "source_commit": (r.get("source") or {}).get("commit"),
        "manifest_sha256": r.get("sha256"),
        "counts": {
            "images": r.get("images"),
            "images_with_url": r.get("images_with_url"),
            "images_without_url": r.get("images_without_url"),
        },
        "per_split": r.get("per_split", {}),
        "label_positives": r.get("label_positives_all_images", {}),
        "provenance": _prov(r.get("provenance")),
        "report": "results/p1/finevip_load.json",
    }


def _prism(r: dict) -> dict[str, Any]:
    return {
        "id": "prism",
        "name": "PRISM",
        "available": True,
        "kind": "synthetic profiles and posts (public research dataset)",
        "unit": "post (grouped by profile)",
        "split_by": "person (profile)",
        "source": None,
        "source_commit": None,
        "manifest_sha256": r.get("sha256"),
        "counts": {
            "profiles": r.get("profiles"),
            "posts": r.get("posts"),
            "captions_missing": r.get("captions_missing"),
        },
        "per_split": {},
        "label_positives": {},
        "profile_attributes": r.get("attribute_presence_profiles", {}),
        "note": "profile attributes are profile targets, not per-post disclosures",
        "provenance": _prov(r.get("provenance")),
        "report": "results/p1/prism_load.json",
    }


DATASETS = {
    "finevip": ("results/p1/finevip_load.json", _finevip),
    "prism": ("results/p1/prism_load.json", _prism),
}


def datasets(root: Path = REPO) -> dict[str, Any]:
    out = []
    for key, (rel, fn) in DATASETS.items():
        r = _read(root / rel)
        if r is None:
            out.append(
                {
                    "id": key,
                    "name": key,
                    "available": False,
                    "report": rel,
                    "reason": "load report not committed yet",
                }
            )
        else:
            out.append(fn(r))
    inv = root / "results" / "p1" / "label_inventory_finevip.csv"
    return {
        "datasets": out,
        "label_inventory": "results/p1/label_inventory_finevip.csv" if inv.exists() else None,
    }
