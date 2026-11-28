# CLAUDE.md — Privacy Post-Check (master thesis prototype)

Reads one image + one caption, scores privacy risks, applies `policy/rules.yaml`, returns
*no warning* / *specific warning* / *request review*. Thesis result = comparison of four detectors
(image-only, text-only, late fusion, early fusion) + effect of the policy layer. The app is a thin
demo, not a product. Phase plan: `docs/phases/index.html`; decisions: `docs/decisions.md`.

## Layout
`src/ppc/` (data labels features models policy evaluation explain api) · `configs/` Hydra ·
`policy/` rules + golden scenarios · `data/` manifests only · `results/` JSON metrics ·
`web/` React+TS · `infra/` Bicep + OIDC bootstrap · `docker/` · `tests/`

## Commands
- Python: `uv sync`, `uv run pytest`, `uv run ruff check .`
- Web: `cd web && npm ci && npm test && npm run build`
- Local stack: `docker compose -f docker/compose.yaml up --build`
- Azure (one-time): `bash infra/bootstrap-azure.sh <owner/repo> [budget-email]` (needs `az login` + `gh auth login`)

## Rules
- Never commit images, model weights, secrets or datasets; `data/` holds manifests/label maps only.
- No uploaded image or caption may be stored or logged (privacy is the thesis topic).
- Azure auth is GitHub OIDC only — never add client secrets. EU region (swedencentral); keep cost tiny (budget €15/mo).
- Policy rules in `policy/rules.yaml` are frozen after Phase 4; changes need a golden-scenario update.
- Experiments: one Hydra config per run, fixed seeds, metrics saved to `results/` as JSON.
- Default branch is `master`; deploy workflow triggers on main/master and `v*` tags (prod).
- Record non-trivial decisions in `docs/decisions.md`.
