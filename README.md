# multimodal-privacy-detection

Master-thesis research prototype (**Privacy Post-Check**). It reads one image and one caption,
scores selected privacy risks, applies a written policy (`policy/rules.yaml`) and returns one of
three actions: *no warning*, *specific warning*, *request review*. The thesis result is the
comparison of four detectors (image-only, text-only, late fusion, early fusion) and the effect of
the policy layer. The app is a thin demo of that result — **not a finished product**.

## Phase documentation

Open [`docs/phases/index.html`](docs/phases/index.html) in a browser: roadmap, architecture and one
interactive page per phase (diagrams, tasks, gate, defence questions).

| Phase | Weeks | Status | Page |
|-------|-------|--------|------|
| P0 Setup, decisions & Azure skeleton | W1–W2 | done | [phase-00-setup.html](docs/phases/phase-00-setup.html) |
| P1 Data & label scheme | W3–W8 | current | [phase-01-data.html](docs/phases/phase-01-data.html) |
| P2 Four detectors | W9–W15 | current | [phase-02-detectors.html](docs/phases/phase-02-detectors.html) |
| P3 App on a mock API | W16–W18 | done | [phase-03-mock-app.html](docs/phases/phase-03-mock-app.html) |
| P4 Policy layer (freeze) | W19–W22 | current | [phase-04-policy.html](docs/phases/phase-04-policy.html) |
| P5 Evaluation | W23–W28 | current | [phase-05-evaluation.html](docs/phases/phase-05-evaluation.html) |
| P6 Real API + Azure production | W29–W33 | current | [phase-06-azure.html](docs/phases/phase-06-azure.html) |
| P7 Thesis writing | W9–W38 | current | [phase-07-writing.html](docs/phases/phase-07-writing.html) |
| P8 Defence preparation | W39–W42 | current | [phase-08-defence.html](docs/phases/phase-08-defence.html) |

Status values: `planned` → `current` → `done`. This table, the roadmap page and each phase
page must agree — `uv run pytest` fails otherwise (see `scripts/check_phase_docs.py`).

### Completed phases

### P0 Setup, decisions & Azure skeleton — done 2026-11-29 (tag `v0-setup`)

- Staging demo live in Azure (Sweden Central): API on Container Apps (scale to zero), web on
  the storage static website. Deploy smoke test returned `/version` → `git_sha 37bc97c`.
- CI (`ci.yml`: ruff, pytest, Vitest, Bicep build, Docker smoke) and CD (`deploy.yml`: OIDC →
  ACR → Bicep → `$web` → smoke test) green on `master`. No stored secrets.
- API skeleton (`src/ppc/api`), web skeleton with CSP meta (`web/`), Docker Compose fallback,
  Bicep (`infra/main.bicep`), `CLAUDE.md`, project agents and skills, decisions D-001…D-014.
- Deviations: Static Web Apps → storage static website (D-011, region policy); default
  branch `master` (D-013); two infra hardening items carried to P3 (D-012).
- Details: [phase-00-setup.html](docs/phases/phase-00-setup.html#outcome).

### P3 App on a mock API — done 2026-12-08 (early, in parallel; D-039)

- Staging demo: Check-a-post and Result screens on a deterministic mock detector; every
  response is flagged `mock: true` (D-041). Verified end to end against Azure on 2026-12-08.
- API contract (`src/ppc/api/schemas.py`) shared with the web app via an exported OpenAPI file
  and a drift test; uploads stay in memory and are never logged (D-040, D-042).
- D-012 hardening migrated: deployer blob write on the storage account only, constrained RBAC
  Administrator, API reads only `models/` (residual risk: D-044).
- Tests: 85 pytest, 13 Vitest, 1 Playwright (local, CI and `npm run e2e:staging`).
- Incident: bootstrap re-deployed a placeholder over the API; fixed and guarded (D-045).
- Details: [phase-03-mock-app.html](docs/phases/phase-03-mock-app.html#outcome).

## Layout

```
configs/   Hydra configs, one per experiment
data/      manifests and label mapping (no images)
policy/    rules.yaml, schema, golden scenarios
src/ppc/   data labels features models policy evaluation explain api thesis defence
results/   saved metrics (JSON) and figures
web/       React 19 + TypeScript app: user check + report, research area (D-064, D-073)
tests/     pytest
colab/     generated Colab notebooks, setup.sh, push_results.sh
tools/     annotator.html — offline annotation tool (blind, keyboard-driven)
docker/    Dockerfiles, compose file
infra/     Azure Bicep + one-time OIDC bootstrap
docs/      phases/, decisions.md, reproduce.md, weekly/
thesis/    chapters (Markdown → Word via pandoc), thesis.yaml, references.bib (Phase 7)
defence/   slides (Markdown → .pptx), demo script, built drill sheet + demo video (Phase 8)
scripts/   repo checks (phase-docs consistency) and, later, table/figure builders
.claude/   Claude Code project agents and skills (see CLAUDE.md)
```

## Quick start

```bash
uv sync --extra data && uv run pytest
cd web && npm ci && npm test && npm run dev
docker compose -f docker/compose.yaml up --build
```

Deployment: one-time `infra/bootstrap-azure.sh <owner/repo>` (see the Phase 0 page → "Azure bootstrap");
then every push to `master` deploys staging, and a `v*` tag deploys prod after approval.

### Phase documentation workflow

Phase pages from Phase 1 on are step-by-step manuals generated from `docs/phases/_src/`
(shared kit + one source per phase): `uv run python scripts/build_docs.py`. CI fails if a built
page is stale. [Phase 1](docs/phases/phase-01-data.html) (current) has 22 steps;
[Phase 2](docs/phases/phase-02-detectors.html) runs in parallel (D-036): code and the FineViP image-encoder pilot now, M1–M4 runs after `splits-v1`.
[Phase 5](docs/phases/phase-05-evaluation.html) runs in parallel for its code only (D-052): cluster bootstrap, the
evaluation runner with its test-split refusals and the table generator, tested on synthetic scores; the single test run waits for `policy-v1.0`.
[Phase 8](docs/phases/phase-08-defence.html) starts early for what needs no results (D-079): one drill sheet from every phase's question bank, slides built like the thesis (D-080), and a recorded demo fallback (D-082).
[Phase 7](docs/phases/phase-07-writing.html) runs in parallel as planned (D-074): chapters in `thesis/` as Markdown → Word via pandoc (D-075), numbers only from `results/` placeholders checked by `python -m ppc.thesis check` (D-078).
[Phase 6](docs/phases/phase-06-azure.html) runs in parallel for infrastructure (D-058): prod release rules, cost guardrails, the Policy
screen, and an ops-check workflow (privacy check, log scan, load test); the frozen detectors wait for `policy-v1.0`.

## Running on Google Colab (GPU)

No GPU is needed locally. GPU stages (Phase 2 training, Phase 5 test evaluation) run on Colab
or Kaggle through thin notebooks that call the same pipeline as the laptop:

| Notebook | Runtime | Purpose |
|----------|---------|---------|
| [`colab/00_setup_check.ipynb`](colab/00_setup_check.ipynb) | CPU | clone at a REF, install locked deps, link Drive, run tests |
| [`colab/01_phase1_data.ipynb`](colab/01_phase1_data.ipynb) | CPU | FineViP + PRISM loading, link audit, image cache |
| [`colab/02_phase2_detectors.ipynb`](colab/02_phase2_detectors.ipynb) | T4 GPU | features, M1–M4 training, calibration |
| [`colab/03_interim_model.ipynb`](colab/03_interim_model.ipynb) | CPU (GPU faster) | interim M1 for the live demo: train → bundle → parity check → publish |
| [`colab/99_end_to_end.ipynb`](colab/99_end_to_end.ipynb) | T4 GPU | every stage of `configs/pipeline.yaml` |

```bash
python scripts/run_pipeline.py --list        # stage status (same on laptop and Colab)
python scripts/run_pipeline.py --phase 1     # run a phase; finished stages are skipped
```

Large files stay on Google Drive (`MyDrive/ppc`); results come back as a `colab/results-…`
branch and pull request. Guide with diagrams and setup checklist: [`docs/colab.html`](docs/colab.html).

### Live model in Azure (interim, D-049/D-050)

Until the thesis labels are frozen, the deployed app serves an **interim image-only model**
(CLIP ViT-B/32 + calibrated logistic heads, FineViP train/val). It is clearly labelled in the
UI and is not a thesis result; M2–M4 answer "needs the thesis labels" (HTTP 409).

1. Colab: run `colab/03_interim_model.ipynb` → trains, builds `checkpoints/bundles/<name>/`,
   checks parity, creates GitHub pre-release `model-<name>`, sets `configs/serving.yaml`, pushes a results branch.
2. GitHub Actions: the "Publish model" workflow (runs on the release, or by hand) uploads the
   hash-checked bundle to Blob `models/<name>/`.
3. Merge the results PR → `deploy.yml` deploys with `PPC_MODEL=<name>`; the smoke test fails
   unless `/analyze` answers with that model. `/version` shows `detector: model`.

Without a model in `configs/serving.yaml` the API keeps the mock detector (D-041).

## Working with Claude Code

`CLAUDE.md` holds the project rules. Project skills (in `.claude/skills/`) run the phase lifecycle:

| Skill | Use it when |
|-------|-------------|
| `/phase-start <n>` | opening a phase: branch, phase page, roadmap + README status |
| `/phase-complete <n>` | closing a phase: gate check, README + HTML docs updated, tag |
| `/defence-questions <n>` | writing or extending a phase's defence question bank |
| `/freeze-artifact <what>` | freezing labels, splits, policy or results (hash + tag + log) |
| `/experiment-run <config>` | running one configured, seeded experiment and saving results |
| `/weekly-note` | writing the weekly supervisor note |

Project agents (in `.claude/agents/`): `methodology-reviewer`, `privacy-reviewer`,
`phase-doc-writer`, `defence-examiner`, `azure-devops`.
