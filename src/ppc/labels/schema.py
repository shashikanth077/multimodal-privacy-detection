"""Post-level annotation schema, version 2 (D-096): five categories, three-valued labels.

One CSV row per (post, annotator). Documented in docs/annotation-schema.md; the guide that
decides the values is docs/annotation-guide.md.

Columns
  schema_version              always SCHEMA_VERSION
  dataset_id                  e.g. "prism"
  post_id                     the manifest item_id (globally unique, e.g. prism:person-001:post1)
  profile_id                  the person (manifest group_id); used for grouped splits only,
                              the annotation tool never shows it
  image_id, caption_id        "img-" / "cap-" + 16 hex of SHA-256 (image file, caption text);
                              used to find the same image or caption in two places
  image, caption              what the annotator sees (image path relative to the image root)
  annotator_id                who labelled the row ("A", "B", "adjudicated", "reference" …)
  C1_… … C5_…                 "1" present · "0" absent · "null" not assessable · "" not done
  severity                    low | medium | high | not_applicable
  evidence_source             image | caption | both | none | uncertain (post level)
  category_evidence           optional, e.g. "C3=caption;C5=image" (one entry per positive)
  image_caption_disagreement  0 | 1
  uncertainty_flag            0 | 1
  annotation_notes            free text (required when uncertainty_flag = 1)
  annotation_timestamp        ISO 8601, set by the tool when the post is confirmed

"null" is never read as "0": a not-assessable label stays unknown in every count, in
agreement (missing value) and in the reference (CLAUDE.md data rules; D-096).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

SCHEMA_VERSION = "post-labels-v2"


@dataclass(frozen=True)
class Category:
    id: str
    column: str
    name: str  # target_category in data/label_mapping.csv


# The five-category taxonomy (D-096). Names must equal the mapped target categories.
CATEGORIES: tuple[Category, ...] = (
    Category("C1", "C1_identity_personal_information", "Identity and Personal Information"),
    Category("C2", "C2_location", "Location"),
    Category("C3", "C3_health", "Health"),
    Category("C4", "C4_financial_information", "Financial Information"),
    Category("C5", "C5_minors", "Minors"),
)
CATEGORY_COLUMNS = tuple(c.column for c in CATEGORIES)
BY_ID = {c.id: c for c in CATEGORIES}
BY_COLUMN = {c.column: c for c in CATEGORIES}
BY_NAME = {c.name: c for c in CATEGORIES}

PRESENT, ABSENT, NOT_ASSESSABLE, NOT_DONE = "1", "0", "null", ""
LABEL_VALUES = (PRESENT, ABSENT, NOT_ASSESSABLE)
SEVERITIES = ("low", "medium", "high", "not_applicable")
EVIDENCE = ("image", "caption", "both", "none", "uncertain")
CATEGORY_EVIDENCE = ("image", "caption", "both")
FLAGS = ("0", "1")

ID_COLUMNS = ("dataset_id", "post_id", "profile_id", "image_id", "caption_id")
COLUMNS: tuple[str, ...] = (
    "schema_version",
    *ID_COLUMNS,
    "image",
    "caption",
    "annotator_id",
    *CATEGORY_COLUMNS,
    "severity",
    "evidence_source",
    "category_evidence",
    "image_caption_disagreement",
    "uncertainty_flag",
    "annotation_notes",
    "annotation_timestamp",
)
ANSWER_COLUMNS: tuple[str, ...] = COLUMNS[COLUMNS.index("annotator_id") :]


def short_hash(prefix: str, data: bytes) -> str:
    return f"{prefix}-{hashlib.sha256(data).hexdigest()[:16]}"


def caption_id(caption: str) -> str:
    return short_hash("cap", caption.encode("utf-8"))


def image_id(sha256_hex: str | None, image_ref: str) -> str:
    """From the manifest's image SHA-256 when known, else from the image reference."""
    if sha256_hex:
        return f"img-{sha256_hex[:16]}"
    return short_hash("img", image_ref.encode("utf-8"))


def read(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: not a {SCHEMA_VERSION} sheet, missing columns {missing}")
    return df[list(COLUMNS)]


def write(df: pd.DataFrame, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df[list(COLUMNS)].to_csv(path, index=False, lineterminator="\n")


def blank(rows: pd.DataFrame) -> pd.DataFrame:
    """Copy with every answer column emptied (keeps ids, image and caption)."""
    out = rows.copy()
    for c in ANSWER_COLUMNS:
        out[c] = ""
    out["schema_version"] = SCHEMA_VERSION
    return out[list(COLUMNS)]


def positives(row: pd.Series | dict) -> set[str]:
    """Category names marked present."""
    return {c.name for c in CATEGORIES if str(row[c.column]) == PRESENT}


def not_assessable(row: pd.Series | dict) -> set[str]:
    return {c.name for c in CATEGORIES if str(row[c.column]) == NOT_ASSESSABLE}


def parse_category_evidence(value: str) -> tuple[dict[str, str], list[str]]:
    """'C3=caption;C5=image' → ({'C3': 'caption', 'C5': 'image'}, problems)."""
    out: dict[str, str] = {}
    problems: list[str] = []
    for part in (p.strip() for p in str(value).split(";")):
        if not part:
            continue
        if "=" not in part:
            problems.append(f"category_evidence entry {part!r} is not C<n>=source")
            continue
        k, v = (x.strip() for x in part.split("=", 1))
        if k not in BY_ID:
            problems.append(f"category_evidence names unknown category {k!r}")
        elif v not in CATEGORY_EVIDENCE:
            problems.append(f"category_evidence source {v!r} not in {list(CATEGORY_EVIDENCE)}")
        elif k in out:
            problems.append(f"category_evidence lists {k} twice")
        else:
            out[k] = v
    return out, problems


def combined_source(sources: Iterable[str]) -> str:
    s = set(sources)
    if "both" in s or {"image", "caption"} <= s:
        return "both"
    return next(iter(s)) if s else "none"


def row_problems(row: pd.Series | dict, allow_incomplete: bool = False) -> list[str]:
    """Problems with one annotation row (empty list = valid). Pure: no file access."""
    p: list[str] = []
    if str(row["schema_version"]) != SCHEMA_VERSION:
        p.append(f"schema_version {row['schema_version']!r} is not {SCHEMA_VERSION}")
    for c in ("dataset_id", "post_id", "image_id", "caption_id"):
        if not str(row[c]).strip():
            p.append(f"{c} is empty")
    values = {c.id: str(row[c.column]).strip() for c in CATEGORIES}
    if all(v == NOT_DONE for v in values.values()) and allow_incomplete:
        return p  # not started yet
    if not str(row["annotator_id"]).strip():
        p.append("annotator_id is empty")
    for cid, v in values.items():
        if v == NOT_DONE:
            p.append(f"{cid} not annotated (use 1, 0 or null)")
        elif v not in LABEL_VALUES:
            p.append(f"{cid} value {v!r} not in {list(LABEL_VALUES)}")
    pos = {cid for cid, v in values.items() if v == PRESENT}
    nulls = {cid for cid, v in values.items() if v == NOT_ASSESSABLE}
    sev = str(row["severity"]).strip()
    ev = str(row["evidence_source"]).strip()
    if sev not in SEVERITIES:
        p.append(f"severity {sev!r} not in {list(SEVERITIES)}")
    elif pos and sev == "not_applicable":
        p.append("a post with a present category needs severity low, medium or high")
    elif not pos and sev != "not_applicable":
        p.append("severity must be not_applicable when no category is present")
    if ev not in EVIDENCE:
        p.append(f"evidence_source {ev!r} not in {list(EVIDENCE)}")
    elif pos and ev == "none":
        p.append("evidence_source none contradicts a present category")
    elif not pos and ev in CATEGORY_EVIDENCE:
        p.append(f"evidence_source {ev} needs at least one present category")
    cat_ev, cat_problems = parse_category_evidence(row["category_evidence"])
    p += cat_problems
    if cat_ev:
        if extra := sorted(set(cat_ev) - pos):
            p.append(f"category_evidence for categories not marked present: {extra}")
        if (
            ev in CATEGORY_EVIDENCE
            and set(cat_ev) == pos
            and combined_source(cat_ev.values()) != ev
        ):
            p.append(
                f"evidence_source {ev} disagrees with category_evidence "
                f"(combined: {combined_source(cat_ev.values())})"
            )
    for flag in ("image_caption_disagreement", "uncertainty_flag"):
        if str(row[flag]).strip() not in FLAGS:
            p.append(f"{flag} must be 0 or 1")
    unsure = str(row["uncertainty_flag"]).strip() == "1"
    if nulls and not unsure:
        p.append(f"{sorted(nulls)} marked null (not assessable): set uncertainty_flag = 1")
    if (unsure or ev == "uncertain") and not str(row["annotation_notes"]).strip():
        p.append("uncertain posts need a one-line annotation_notes")
    ts = str(row["annotation_timestamp"]).strip()
    if not ts:
        p.append("annotation_timestamp is empty")
    else:
        try:
            datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            p.append(f"annotation_timestamp {ts!r} is not ISO 8601")
    return p


def is_done(row: pd.Series | dict) -> bool:
    return all(str(row[c]).strip() != NOT_DONE for c in CATEGORY_COLUMNS)


def category_names() -> list[str]:
    return [c.name for c in CATEGORIES]


def check_taxonomy(mapped_categories: Sequence[str]) -> list[str]:
    """The mapping table and the schema must name the same five categories."""
    want, have = set(category_names()), set(mapped_categories)
    out = []
    if want - have:
        out.append(f"schema categories not mapped in the table: {sorted(want - have)}")
    if have - want:
        out.append(f"mapped categories missing from the schema: {sorted(have - want)}")
    return out
