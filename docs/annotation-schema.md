# Annotation schemas (Phase 1)

Two separate, versioned schemas. Their code is the source of truth:
`src/ppc/labels/schema.py` (post labels) and `src/ppc/labels/actions.py` (actions). The
guide that decides the values is `docs/annotation-guide.md`.

## 1. Post-level privacy labels — `post-labels-v2` (D-097)

One CSV row per (post, annotator). Blank sheets are written by `ppc.labels.annotate`; the
offline tool `tools/annotator.html` fills them.

| Column | Values | Notes |
|--------|--------|-------|
| `schema_version` | `post-labels-v2` | |
| `dataset_id` | e.g. `prism` | |
| `post_id` | manifest `item_id`, e.g. `prism:person-001:post1` | globally unique |
| `profile_id` | manifest `group_id` | grouped splits only; the tool never shows it |
| `image_id` | `img-` + 16 hex of the image SHA-256 | finds one image in two posts or splits |
| `caption_id` | `cap-` + 16 hex of SHA-256(caption) | finds repeated captions; pairing check |
| `image`, `caption` | what the annotator sees | image path relative to the PRISM folder |
| `annotator_id` | `A`, `B`, `adjudicated`, `reference` | one annotator per sheet |
| `C1_identity_personal_information` … `C5_minors` | `1` present · `0` absent · `null` not assessable · empty = not done | `null` is never `0` |
| `severity` | `low` · `medium` · `high` · `not_applicable` | n/a exactly when no category is `1` |
| `evidence_source` | `image` · `caption` · `both` · `none` · `uncertain` | `none` exactly when no category is `1` |
| `category_evidence` | e.g. `C3=caption;C5=image` | optional per present category; must agree with `evidence_source` |
| `image_caption_disagreement` | `0` · `1` | D-019 |
| `uncertainty_flag` | `0` · `1` | must be `1` when any category is `null` |
| `annotation_notes` | text | required when uncertain |
| `annotation_timestamp` | ISO 8601 | set when the post is confirmed |

**Consistency rules** (checked by `schema.row_problems`, used by `annotate validate`,
`labels.validate`, `reference` and `finalize`): every category answered; severity and
evidence agree with the present categories; category evidence only for present categories;
null ⇒ uncertainty flag; uncertain ⇒ note; valid timestamp; no duplicate (post, annotator).

**What happens to `null`.** Agreement treats it as a missing rating (κ on posts where both
annotators gave 1/0; α with null as "not rated"). The reference keeps it. `finalize` leaves a
post with a remaining `null` out of the training manifests and lists it in the split report —
it is never counted as a negative (the detectors have no missing-label masking; D-097).

**Version history.** v1 (until 2026-12-21): `item_id, image, caption, labels, evidence,
disagreement, unsure, notes` with the 11 categories of D-006. No v1 annotations exist; all
blank sheets were regenerated as v2.

## 2. Publication actions — `actions-v2` (D-094b, D-097)

A separate sheet, labelled on a separate day and without the category labels in view.

| Column | Values |
|--------|--------|
| `item_id` | post id (same as `post_id` above) |
| `image_url`, `caption` | the post |
| `annotator_id` | `A`, `B`, … (required when an action is given) |
| `action` | `no_warning` (Allow) · `specific_warning` (Warn) · `request_review` (Hold for review) |
| `reason` | required for `specific_warning` and `request_review` |
| `annotation_timestamp` | ISO 8601 |

Annotators never see model scores, keyword-baseline (KW) hits, the interim policy's output or
any AI recommendation. The RQ3 reference is built from these labels only
(`ppc.labels.actions reference`), never from the policy engine.
