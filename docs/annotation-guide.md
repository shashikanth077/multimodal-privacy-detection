# Annotation guide — post-level privacy categories (Phase 1)

Status: **draft** until D-006 closes (week 5); frozen with the label scheme (tag `labels-v1`).

## What you label
One **post** = one image + its caption. For each target category answer: *does this post
itself disclose it?* Zero, one or several categories per post.

## Rules
1. **Only what the post shows.** Use the visible image and the caption text. Never use the
   profile, other posts of the same person, or what you know about the dataset. You will not
   be shown profile attributes (D-026).
2. **Evidence source.** For each category you tick, choose where it comes from: `image`,
   `caption` or `both`. The tool refuses to confirm a post until every label has one.
3. **Disagreement flag** (`d`): image and caption point in different directions, e.g. a
   harmless photo with a revealing caption (D-019). Used for error analysis only.
4. **Unsure** (`u`): when you cannot decide. Unsure posts are discussed after the agreement
   run; never silently resolved.
5. **Blind.** Annotator B never sees A's labels; neither sees model outputs.

## Categories
Filled from `data/label_mapping.csv` when D-006 closes: one row per target category with its
risk tier, a definition, positive/negative rules and two synthetic examples.

| Category | Tier | Positive when… | Not positive when… | Examples |
|----------|------|----------------|--------------------|----------|
| _tbd (D-006)_ | | | | |

## Workflow (commands)

| Step | Who | Command / tool | Output |
|------|-----|----------------|--------|
| 1. Blank sheet | — | `python scripts/run_pipeline.py --stages annotate.sheet` | `data/annotations/sheet_a_blank.csv` |
| 2. Annotate all posts | A (you) | open `tools/annotator.html` → load sheet, `data/label_mapping.csv`, PRISM image folder → **Export** | save as `data/annotations/a.csv` |
| 3. Validate | — | `uv run python -m ppc.labels.annotate validate data/annotations/a.csv` | no problems listed |
| 4. Sample for B | — | `python scripts/run_pipeline.py --stages annotate.sample` | `data/annotations/sheet_b_blank.csv` (≥ 200, stratified, blank) |
| 5. Annotate sample | B | same tool, B's own browser | save as `data/annotations/b.csv` |
| 6. Agreement | — | `python scripts/run_pipeline.py --stages labels.agreement` | `results/p1/agreement.json` |
| 7. Refine (κ < 0.60) | A + B | sharpen definition here, re-annotate that category, keep round-1 files | `results/p1/agreement_round2.json` |
| 8. Adjudicate | A + B | for every A≠B post, agree final labels → `data/annotations/adjudication.csv` (same columns) | adjudication file |
| 9. Reference | — | `python scripts/run_pipeline.py --stages labels.reference` | `data/annotations/reference.csv` |

Keyboard in the tool: `1`…`9`,`0` toggle a category · `i`/`c`/`b` evidence · `u` unsure ·
`d` disagreement · `Enter` confirm & next · `←`/`→` move · `n` next unconfirmed. Work is
autosaved in the browser; nothing is uploaded.
