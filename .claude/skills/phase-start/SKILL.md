---
name: phase-start
description: Open a thesis phase (P1–P8) — check the previous gate, create the phase branch, write its interactive HTML page, and set the phase to "current" in README.md and docs/phases/index.html. Use when the user says "start phase N" or "begin phase N".
---

# Start phase N

Argument: the phase number `N` (0–8). Phase names, weeks, hours and gates are in the
`PHASES` array of `docs/phases/index.html`; rules are in `CLAUDE.md`.

## 1. Check the previous phase is closed
- Previous phase `N-1` (P7 runs in parallel and does not block) must be `done` in
  `docs/phases/index.html` and its gate tag(s) must exist (`git tag -l`).
- If not: list exactly which gate items are open (read its page's gate list) and ask the
  user whether to close it first with `/phase-complete N-1` or to start anyway. Starting
  anyway is allowed only if the user says so; record it as a decision (D-xxx) with the reason.

## 2. Branch
- Create `feature/phase-N-<slug>` from up-to-date `master` (CLAUDE.md "Git branches").
  Commit and push only when the user asks. If the session cannot push that branch, push the
  same commits to the session's development branch and say so.

## 3. Plan the phase concretely
- Re-read the thesis plan sections for this phase (see the PHASES description, `CLAUDE.md`,
  `docs/decisions.md`). Turn them into week-by-week tasks with hours that sum to the phase
  budget, a gate checklist, decisions to close, and risks with fallbacks.
- Ask the user only about decisions that are genuinely theirs and block the work (e.g.
  target categories, compute). Everything else: pick the plan's default and note it.

## 4. Write the phase page
- Delegate to the `phase-doc-writer` agent (or follow its instructions directly) to create
  `docs/phases/phase-0N-<slug>.html` with `data-phase-status="current"`, the diagrams, tasks,
  gate, decisions and an initial defence question bank (`/defence-questions N`).

## 5. Update status everywhere (must stay consistent)
- `docs/phases/index.html`: PHASES entry for N → `status:'current'` (and P7 → `current` when
  P2 starts, since writing begins in W9).
- `README.md` phase table: row N → `current`, page column → link to the new page.
- `docs/decisions.md`: add the phase's open decisions as `open` rows.

## 6. Scaffold code for the phase
- Create the modules, configs, tests and empty result folders the phase needs, with
  docstrings that point to the phase page. Keep CI green.

## 6b. Pipeline, Colab, Kaggle and web
- Add the phase's runnable steps as stages in `configs/pipeline.yaml` (and the STAGES list in
  `docs/colab.html`, same order). Make sure the phase's notebook in
  `scripts/build_notebooks.py` covers them and regenerate both `colab/` and `kaggle/`
  (`uv run python scripts/build_notebooks.py`); `99_end_to_end` must still run end to end.
- If the phase produces something the app shows (results, dataset or label state), expose it
  through the API from committed files and update `web/` in the same branch (user rule,
  2026-12-21). Add new libraries or modules to `docs/technical.html`.

## 7. Verify and commit
- `uv run ruff check . && uv run pytest` (includes the phase-docs consistency check);
  `cd web && npm test` if web changed.
- Playwright check of the new page (no console errors; 1100 px and 390 px without
  horizontal scroll); look at diagram screenshots for overlaps.
- Commit `docs: start phase N — <name>` and push. Report to the user: the page path, the
  first week's tasks, and the decisions they must make.
