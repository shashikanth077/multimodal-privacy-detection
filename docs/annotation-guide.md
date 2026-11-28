# Annotation guide — post-level privacy categories (Phase 1)

Status: **draft**. Category definitions are filled in when D-006 closes (week 5). This guide
is frozen together with the label scheme (tag `labels-v1`).

## What you label
One **post** = one image + its caption. For each target category, answer: *does this post
itself disclose it?* Multi-label: zero, one or several categories.

## Rules
1. **Only what the post shows.** Use the visible image content and the caption text. Never use
   the profile, other posts of the same person, or what you know about the dataset.
   (A PRISM profile attribute is a label for the *profile*, not for every post.)
2. **Evidence source.** For each positive category, note where it comes from: `image`,
   `caption` or `both`. This feeds the evidence field of the API and the error analysis.
3. **Disagreement flag.** Tick `disagreement` when image and caption point in different
   directions (e.g. a harmless photo with a revealing caption). Used for error analysis only.
4. **When unsure, say so.** Use `unsure` instead of guessing; unsure items are discussed after
   the agreement is computed, never silently resolved.
5. **Blind.** Annotators do not see each other's labels or model outputs.

## Categories (filled in at D-006)

| Category | Risk tier | Positive when… | Not positive when… | Example (synthetic) |
|----------|-----------|----------------|--------------------|---------------------|
| _tbd_ | low/high | | | |

## Process
1. Annotator A (student) labels the full post-level subset.
2. Annotator B labels a stratified random sample of **≥ 200 posts** (D-016), blind.
3. `uv run python -m ppc.labels.agreement ann_a.csv ann_b.csv results/p1/agreement.json`.
4. Categories with κ < 0.60 → refine the definition, re-annotate that category, report both
   rounds (the first round is never hidden).
5. Disagreements are resolved by discussion; the resolved labels become the reference.

File format: `item_id,labels,evidence,disagreement,unsure` — labels and evidence are
`;`-separated (`address_or_identifier;face`, `image;both`).
