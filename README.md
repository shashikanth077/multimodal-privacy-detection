# multimodal-privacy-detection

Master-thesis research prototype (**Privacy Post-Check**). It reads one image and one caption,
scores selected privacy risks, applies a written policy (`policy/rules.yaml`) and returns one of
three actions: *no warning*, *specific warning*, *request review*. The thesis result is the
comparison of four detectors (image-only, text-only, late fusion, early fusion) and the effect of
the policy layer. The app is a thin demo of that result — **not a finished product**.

## Phase documentation

Open [`docs/phases/index.html`](docs/phases/index.html) in a browser: roadmap, architecture and one
interactive page per phase (diagrams, tasks, gate, defence questions).

| Phase | Weeks | Page |
|-------|-------|------|
| P0 Setup, decisions & Azure skeleton | W1–W2 | [phase-00-setup.html](docs/phases/phase-00-setup.html) |
| P1 Data & label scheme | W3–W8 | planned |
| P2 Four detectors | W9–W15 | planned |
| P3 App on a mock API | W16–W18 | planned |
| P4 Policy layer (freeze) | W19–W22 | planned |
| P5 Evaluation | W23–W28 | planned |
| P6 Real API + Azure production | W29–W33 | planned |
| P7 Thesis writing | W9–W38 | planned |
| P8 Defence preparation | W39–W42 | planned |

## Layout

```
configs/   Hydra configs, one per experiment
data/      manifests and label mapping (no images)
policy/    rules.yaml, schema, golden scenarios
src/ppc/   data labels features models policy evaluation explain api
results/   saved metrics (JSON) and figures
web/       React + TypeScript app
tests/     pytest
docker/    Dockerfiles, compose file
infra/     Azure Bicep + one-time OIDC bootstrap
docs/      phases/, decisions.md, reproduce.md, weekly/
```

## Quick start

```bash
uv sync && uv run pytest
cd web && npm ci && npm test && npm run dev
docker compose -f docker/compose.yaml up --build
```

Deployment: see [`docs/phases/phase-00-setup.html`](docs/phases/phase-00-setup.html) → "Azure bootstrap".
