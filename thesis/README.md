# Thesis (Phase 7)

Chapters are Markdown in `chapters/`, built in file-name order into one Word file with pandoc,
using the VGTU Word template as the reference style (D-075). Numbers are never typed by hand
(rule 5, D-078): they come from committed `results/` files through placeholders.

```bash
uv run python -m ppc.thesis check            # runs in CI (pytest); --strict = draft-v1 gate
uv run python -m ppc.thesis stats            # words per chapter, values not available yet
uv run python -m ppc.thesis build            # thesis/build/thesis.md (+ .docx if pandoc is installed)
```

| Placeholder | Result |
|---|---|
| `{{num:results/p5/test/evaluation.json#by_source.prism.rq1.M4.macro_ap.estimate:.3f}}` | one value, formatted (`.3f`, `.1%`, …) |
| `{{table:results/p5/tables/test/rq1_prism.md}}` | a generated table (`ppc.evaluation.tables`) |

Missing files or keys render as *not available yet* and are listed by `check`. In the chapters
listed under `numbers_from_results` (`thesis.yaml`) a decimal number or percentage outside a
placeholder fails the check; so does a placeholder that reads a validation rehearsal
(`results/p5/val/`) or an interim-model file (D-049). Add `<!-- number-ok -->` to a line only for
numbers that are not results (e.g. a quoted article's figure) and say why in the same comment.
Every `D-xxx` must exist in `docs/decisions.md`.

Local, never committed: `reference.docx` (your VGTU Word file, contains personal data) and
`build/`. Port the existing introduction and literature review once (W9–W10):

```bash
pandoc thesis.docx -t markdown --extract-media=thesis/media -o thesis/chapters/02-literature-review.md
```

then split the introduction into `01-introduction.md`. Figures that contain no personal data may
go in `thesis/media/`.

## Figures

Diagrams are drawn by code in `figures/` (no numbers in them; result figures come from
`ppc.evaluation.tables`). A test checks each committed SVG is current.

```bash
uv run python thesis/figures/fig1_inference_flow.py   # Fig. 1, inference flow (Introduction 1.8.3)
cd web && node ../thesis/figures/render_svg.cjs ../thesis/figures/fig1-inference-flow.svg ../thesis/figures/fig1-inference-flow.png
```
