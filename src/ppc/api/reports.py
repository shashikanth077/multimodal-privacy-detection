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

import csv
import io
import json
from pathlib import Path
from typing import Any

from ppc.api.settings import REPO
from ppc.labels.taxonomy import BY_NAME  # pandas-free: the API image has no pandas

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
        "labels": labels(root),
    }


LABEL_REPORTS = {
    "mapping": "results/p1/mapping_check.json",
    "audit": "results/p1/audit.json",
    "eligibility": "results/p1/prism_eligibility.json",
    "validation": "results/p1/validation_pre_annotation.json",
    "power": "results/p1/power.json",
    "practice_a": "results/p1/practice_a.json",
    "practice_b": "results/p1/practice_b.json",
    "pilot_agreement": "results/p1/pilot_agreement.json",
    "agreement": "results/p1/agreement.json",
    "drift": "results/p1/drift.json",
    "quality_a": "results/p1/quality_a.json",
    "quality_b": "results/p1/quality_b.json",
    "conflict_reasons": "results/p1/conflict_reasons.json",
}
AGREEMENT_FIELDS = (
    "kappa",
    "alpha",
    "positive_agreement",
    "negative_agreement",
    "pabak",
    "ac1",
    "meets_gate",
    "n_both_assessable",
)


def _sheet_status(path: str, block: dict) -> dict[str, Any]:
    s = block.get("summary") or {}
    return {
        "sheet": path.rsplit("/", 1)[-1],
        "posts": s.get("posts"),
        "annotated": s.get("annotated"),
        "annotators": s.get("annotators", []),
        "errors": len(block.get("errors") or []),
    }


def _power(p: dict | None) -> dict[str, Any] | None:
    """Pilot prevalence and projected validation positives (D-020, D-102): a planning
    estimate from the pilot sheets, shown as such; the test split's projection is left out."""
    if not p:
        return None
    cats = []
    for cid, v in (p.get("projection") or {}).items():
        row: dict[str, Any] = {"id": cid, "name": v.get("name"), "tier": v.get("tier")}
        if v.get("available"):
            row.update(
                prevalence=v.get("planning_prevalence"),
                prevalence_low=v.get("planning_prevalence_low"),
                val_expected=(v.get("expected_positives") or {}).get("val"),
                val_pessimistic=(v.get("pessimistic_positives") or {}).get("val"),
                recall_ci_halfwidth_val=v.get("recall_ci_halfwidth_val"),
                below_min=v.get("below_min_val_positives"),
            )
        cats.append(row)
    sizes = p.get("split_sizes") or {}
    return {
        "basis": p.get("basis"),
        "min_val_positives": p.get("min_val_positives"),
        "assumed_recall_for_ci": p.get("assumed_recall_for_ci"),
        "n_posts": p.get("n_posts"),
        "val_posts": sizes.get("val"),
        "pilot_posts": {k: (v or {}).get("n_done") for k, v in (p.get("sheets") or {}).items()},
        "categories": cats,
        "flagged": p.get("flagged") or [],
        "flagged_high_risk": p.get("flagged_high_risk") or [],
        "provenance": _prov(p.get("provenance")),
    }


def _agreement(ag: dict | None, kind: str) -> dict[str, Any] | None:
    if not ag:
        return None
    return {
        "kind": kind,
        "n_items": ag.get("n_items"),
        "categories": [
            {"id": cid, "name": v.get("name"), **{k: v.get(k) for k in AGREEMENT_FIELDS}}
            for cid, v in (ag.get("categories") or {}).items()
        ],
        "below_gate": ag.get("below_gate") or [],
    }


def _quality(root: Path) -> dict[str, Any] | None:
    """Label-quality reports (D-118): practice scores, agreement (pilot, blind sample, A's
    drift retest) with prevalence-robust measures, annotator statistics, reason codes."""
    r = {k: _read(root / LABEL_REPORTS[k]) for k in LABEL_REPORTS}
    practice = [
        {
            "annotator": who,
            "share_correct": v.get("share_correct"),
            "correct": v.get("correct"),
            "decisions": v.get("decisions"),
            "passed": v.get("passed"),
        }
        for who, v in (("A", r["practice_a"]), ("B", r["practice_b"]))
        if v
    ]
    annotators = [
        {
            "annotator": who,
            "done": v.get("done"),
            "sessions": (v.get("timing") or {}).get("sessions"),
            "median_seconds_per_post": (v.get("timing") or {}).get("median_seconds_per_post"),
            "fast_share": (v.get("timing") or {}).get("fast_share"),
            "uncertain_share": v.get("uncertain_share"),
            "warnings": v.get("warnings") or [],
        }
        for who, v in (("A", r["quality_a"]), ("B", r["quality_b"]))
        if v
    ]
    agreements = [
        a
        for a in (
            _agreement(r["pilot_agreement"], "pilot"),
            _agreement(r["agreement"], "blind sample (gate)"),
            _agreement(r["drift"], "A retest (drift)"),
        )
        if a
    ]
    reasons = r["conflict_reasons"]
    if not (practice or annotators or agreements or reasons):
        return None
    return {
        "practice": practice,
        "agreements": agreements,
        "annotators": annotators,
        "reasons": (
            {
                "conflicts": reasons.get("conflicts"),
                "not_coded": reasons.get("not_coded"),
                "categories": reasons.get("categories") or {},
            }
            if reasons
            else None
        ),
        "data_card": (root / "results/p1/data_card.md").exists(),
    }


MAPPING_TABLE = "data/label_mapping.csv"


def _mapping_rows(root: Path) -> list[dict[str, Any]]:
    """FineViP label → thesis category (D-096), straight from the committed mapping table.

    The interim demo model still scores FineViP's own categories; this is how they map.
    Read with the csv module: code imported by the API must not need pandas.
    """
    try:
        text = (root / MAPPING_TABLE).read_text(encoding="utf-8")
    except OSError:
        return []
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        if r.get("source_dataset") != "finevip":
            continue
        target = (r.get("target_category") or "").strip() or None
        cat = BY_NAME.get(target) if target else None
        rows.append(
            {
                "source_label": r.get("source_label"),
                "decision": r.get("decision"),
                "target_id": cat.id if cat else None,
                "target": target,
                "tier": (r.get("risk_tier") or "").strip() or None,
            }
        )
    return rows


def _progress(root: Path, quality: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Phase 1 steps (D-118 workflow), each done only once its committed report exists."""
    have = lambda rel: (root / rel).exists()  # noqa: E731
    practice = (quality or {}).get("practice") or []
    passed = [p for p in practice if p.get("passed")]
    steps = [
        ("practice", "Practice set (A and B, 80%)",
         "done" if len(passed) >= 2 else "in_progress" if practice else "open",
         "results/p1/practice_{a,b}.json"),
        ("pilot", "Pilot agreement (40 posts)",
         "done" if have("results/p1/pilot_agreement.json") else "open",
         "results/p1/pilot_agreement.json"),
        ("power", "Power check (D-020)",
         "done" if have("results/p1/power.json") else "open", "results/p1/power.json"),
        ("annotate", "All posts labelled (A)",
         "done" if have("results/p1/quality_a.json") else "open", "results/p1/quality_a.json"),
        ("agreement", "Blind-sample agreement (gate)",
         "done" if have("results/p1/agreement.json") else "open", "results/p1/agreement.json"),
        ("validate", "Reference labels validated",
         "done" if have("results/p1/validation.json") else "open", "results/p1/validation.json"),
        ("splits", "Final splits + data card",
         "done" if have("results/p1/splits_report.json") else "open",
         "results/p1/splits_report.json"),
        ("freeze", "Frozen: labels-v1, splits-v1",
         "done" if have("data/frozen/labels-v1.sha256") and have("data/frozen/splits-v1.sha256")
         else "open", "data/frozen/"),
    ]  # fmt: skip
    return [{"id": i, "label": t, "status": st, "source": src} for i, t, st, src in steps]


def labels(root: Path = REPO) -> dict[str, Any]:
    """Phase 1 label state (D-096/D-097) from the committed P1 reports, never typed by hand.

    Taxonomy and tiers come from the mapping check; FineViP target counts from the audit
    (train/val only: the test split is never counted); annotation status from the
    validation report. Each part says `available: false` when its file is missing.
    """
    mapping = _read(root / LABEL_REPORTS["mapping"])
    audit = _read(root / LABEL_REPORTS["audit"])
    elig = _read(root / LABEL_REPORTS["eligibility"])
    val = _read(root / LABEL_REPORTS["validation"])
    power = _read(root / LABEL_REPORTS["power"])
    quality = _quality(root)

    taxonomy: list[dict[str, Any]] = []
    if mapping:
        for name, tier in (mapping.get("categories") or {}).items():
            cat = BY_NAME.get(name)
            taxonomy.append({"id": cat.id if cat else None, "name": name, "tier": tier})
        taxonomy.sort(key=lambda c: c["id"] or "~")
    targets: dict[str, Any] = {}
    fv = ((audit or {}).get("datasets") or {}).get("finevip") or {}
    for split, b in (fv.get("target_category_counts") or {}).items():
        if split == "test":  # never shown, even if a report held it
            continue
        targets[split] = {
            "items": b.get("items"),
            "positives": b.get("positives", {}),
            "items_without_any_target": b.get("items_without_any_target"),
            "of_which_public": b.get("of_which_public"),
            "of_which_only_labels_outside_the_taxonomy": b.get(
                "of_which_only_labels_outside_the_taxonomy"
            ),
        }
    return {
        "available": bool(mapping or audit or elig or val or power or quality),
        "schema_version": "post-labels-v2",
        "taxonomy": taxonomy,
        "mapping": (
            {k: mapping.get(k) for k in ("valid", "rows", "mapped", "excluded")}
            if mapping
            else None
        ),
        "finevip_targets": targets,
        "finevip_targets_note": fv.get("target_category_counts_note"),
        "prism_eligibility": (
            {
                k: elig.get(k)
                for k in ("posts", "eligible", "excluded_no_image", "excluded_no_caption")
            }
            if elig
            else None
        ),
        "annotation": (
            {
                "valid": val.get("valid"),
                "errors": len(val.get("errors") or []),
                "warnings": len(val.get("warnings") or []),
                "sheets": [_sheet_status(p, b) for p, b in (val.get("sheets") or {}).items()],
                "leakage": {
                    k: (val.get("leakage") or {}).get(k)
                    for k in (
                        "profiles_in_two_splits",
                        "images_in_two_splits",
                        "captions_in_two_splits",
                    )
                },
                "provenance": _prov(val.get("provenance")),
            }
            if val
            else None
        ),
        "power": _power(power),
        "quality": quality,
        "progress": _progress(root, quality),
        "mapping_rows": _mapping_rows(root),
        "gate": "labels-v1",
        # frozen only once scripts/freeze.py recorded it (data/frozen/labels-v1.sha256)
        "gate_frozen": (root / "data" / "frozen" / "labels-v1.sha256").exists(),
        "reports": [v for v in LABEL_REPORTS.values() if (root / v).exists()],
    }
