---
name: phase-complete
description: Close a thesis phase end to end — verify the gate, run the reviewer agents, update README.md and the HTML docs (phase page outcome + roadmap status), update decisions and reproduce docs, and tag. Use when the user says "phase N is done", "complete phase N" or "close phase N", and whenever a phase's gate items are all met.
---

# Complete phase N

A phase is not complete until **code, README.md and the HTML docs all say so and agree**.
Follow every step; if one cannot be done, stop and tell the user which and why.

## 1. Gate verification (evidence, not ticks)
- Read the gate list on `docs/phases/phase-0N-*.html`. For each item, find evidence: a
  file, a test, a tag, a CI run, a results JSON, a deployed URL. List item → evidence.
- `uv run ruff check . && uv run ruff format --check . && uv run pytest`;
  `cd web && npm run typecheck && npm test` if web exists in this phase.
- CI on the branch/master is green (`gh api repos/{owner}/{repo}/actions/runs?branch=...`).
- For P0/P3/P6: the Azure staging deploy run is green and `/version` returns the SHA.
- Any item without evidence → the phase is **not** complete. Report what is missing; stop.

## 2. Reviews
- Run the `methodology-reviewer` agent (P1, P2, P4, P5 mandatory).
- Run the `privacy-reviewer` agent (P0, P1, P3, P6 mandatory; others if data/API/infra changed).
- Blockers must be fixed before continuing; majors are fixed or recorded as decisions.

## 3. Freeze and tag
- Use `/freeze-artifact` for anything this phase freezes (labels, splits, models, policy,
  results). Create the phase gate tag(s) listed in the PHASES entry (e.g. `labels-v1`).

## 4. Update the HTML docs
- Phase page: `<body data-phase-status="done">`; add/refresh the `id="outcome"` section at
  the top: delivered items with code paths, gate tags, key numbers **copied from generated
  results files (cite the file)**, deviations from plan and why, time spent vs budget.
- Update diagrams so they show what was actually built (rename, remove "planned" parts).
- Extend the defence bank with `/defence-questions N` so it covers everything delivered,
  including questions about each deviation.
- `docs/phases/index.html`: PHASES entry N → `status:'done'`; next phase stays `planned`
  until `/phase-start` (do not create its page here). Update the gate table and the
  architecture/Gantt text if reality changed.

## 5. Update README.md
- Phase table row N → `done`, page column links to the phase page.
- Add an entry under "Completed phases":
  `### PN <name> — done <YYYY-MM-DD> (tag <tag>)` + 3–6 bullets: what exists, where, key
  numbers (generated), deviations.
- Update "Layout", "Quick start" and any commands that changed in this phase.

## 6. Other docs
- `docs/decisions.md`: close decisions decided in this phase (status `decided`, date).
- `docs/reproduce.md`: one row per table/figure/artefact produced, with command and tag.
- `docs/weekly/`: write the closing weekly note (`/weekly-note`).
- `CLAUDE.md`: update commands/layout/rules if the phase changed them.
- `docs/technical.html`: add libraries, modules or stages the phase introduced.
- `.claude/skills/` and `.claude/agents/`: update any step, path or rule the phase changed.
- Notebooks and app: `uv run python scripts/build_notebooks.py --check` passes for `colab/`
  and `kaggle/`; `python scripts/run_pipeline.py --all --dry-run` shows no stage whose inputs
  no stage produces; the web app shows the phase's state from API files.

## 7. Verify consistency and commit
- `uv run python scripts/check_phase_docs.py` must print `phase docs OK`.
- Playwright check of the phase page and `index.html` (no console errors, 390 px OK).
- Commit `docs: complete phase N — <name>`, push branch and tags. Summarise for the user:
  gate evidence, tags, what changed in README and HTML, and the next phase to start.
