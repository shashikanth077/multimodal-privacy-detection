# Privacy Post-Check

**Multimodal privacy violation detection in social media posts with policy-constrained decision rules**

[![CI](https://github.com/shashikanth077/multimodal-privacy-detection/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/shashikanth077/multimodal-privacy-detection/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-blue)
![React 19](https://img.shields.io/badge/react-19-61dafb)
![FastAPI](https://img.shields.io/badge/api-FastAPI-009688)
![Azure](https://img.shields.io/badge/deploy-Azure%20Container%20Apps-0078d4)
![Status: research prototype](https://img.shields.io/badge/status-research%20prototype-orange)

**▶ Live demo (Azure staging):** <https://stppcstaging53gt3oz7.z1.web.core.windows.net/> ·
**📖 Interactive roadmap:** [`docs/phases/index.html`](docs/phases/index.html) ·
**🧭 [Whole-project overview](docs/phases/overview.html)** ·
**🛠 [Technical documentation](docs/technical.html)** (Python topics, libraries, frameworks, tools) ·
**📸 [Screenshots](#screenshots)**

<p align="center">
  <img src="docs/screenshots/check-filled.png" alt="Check a post: a draft image and caption ready to be checked" width="49%">
  <img src="docs/screenshots/report-top.png" alt="Privacy report: recommendation first, then what was found" width="49%">
</p>

Master's thesis research prototype (VILNIUS TECH, Engineering of AI). Before a post goes online,
Privacy Post-Check reads **one image and one caption** and does four things:

1. It scores selected privacy risks, one **calibrated** score per category. The thesis uses five categories (D-096): C1 identity and personal information, C2 location, C3 health, C4 financial information, C5 minors.
2. It applies a **written, versioned policy** (`policy/rules.yaml`). No machine learning runs in this step.
3. It returns exactly one of three actions: **no warning**, **specific warning** or **request review**.
4. It gives a fixed, human-readable reason for that action.

> **The thesis result is the comparison, not the app.** Four detectors (image-only, text-only,
> late fusion, early fusion) are trained on the same splits and features. The evaluation asks
> what each modality adds and what a rule layer changes. The web app is a thin, honest demo of
> that result. It is **not a finished product**.

---

## Contents

- [Why this project](#why-this-project)
- [How it works](#how-it-works)
- [Research questions](#research-questions)
- [Highlights](#highlights)
- [The app](#the-app)
- [Screenshots](#screenshots)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Reproducibility rules](#reproducibility-rules)
- [Privacy by design](#privacy-by-design)
- [Roadmap and status](#roadmap-and-status)
- [Repository layout](#repository-layout)
- [GPU work on Colab and Kaggle](#gpu-work-on-colab-and-kaggle)
- [Thesis and defence tooling](#thesis-and-defence-tooling)
- [Working with Claude Code](#working-with-claude-code)

---

## Why this project

People often share more than they mean to: a house number in the background, a boarding pass on
the table, a caption that names a child's school. Most privacy-risk detectors look at only one
modality, and they hand back a raw score that a user cannot act on. This project tests three ideas:

- **Do image and caption together catch more than either alone?** And does *how* they are fused matter?
- **Can a transparent rule layer turn scores into consistent, explainable actions?** The thresholds
  live in a file you can read, diff and freeze, not inside a model.
- **Can a demo be honest about uncertainty?** The app never shows a number that the API did not
  return from a committed file. Where no number exists yet, it says "not available yet".

## How it works

```mermaid
flowchart LR
    A[Image] --> E1[Image encoder]
    B[Caption] --> E2[Text encoder]
    E1 --> M1[M1 image-only]
    E2 --> M2[M2 text-only]
    M1 --> M3[M3 late fusion]
    M2 --> M3
    E1 --> M4[M4 early fusion]
    E2 --> M4
    M1 & M2 & M3 & M4 --> C[Calibrated scores per category]
    C --> P{{"Policy engine<br/>policy/rules.yaml<br/>deterministic, most severe wins"}}
    P --> R1[no_warning]
    P --> R2[specific_warning]
    P --> R3[request_review]
```

| Detector | Input | Idea |
|----------|-------|------|
| **M1** image-only | image embedding | what the picture alone reveals |
| **M2** text-only | caption embedding | what the words alone reveal |
| **M3** late fusion | M1 + M2 scores | combine two independent opinions |
| **M4** early fusion | joint embedding | learn image–text interactions |

All four use the **same splits, posts and features**, so any difference comes only from modality
or fusion. Splits are made by person for PRISM and by image for FineViP. The **policy engine** is
deterministic: the same scores always give the same action and the same fixed reason text. No
language model sits in the decision path. Both the evaluation code and the API read one policy
file, so thresholds are never copied into code.

## Research questions

| RQ | Question | Measured by |
|----|----------|-------------|
| **RQ1** | Image, caption or both? | P / R / F1 per category, macro & micro, 95% bootstrap CI |
| **RQ2** | Late vs early fusion? | Δ macro-F1, Δ high-risk recall, paired bootstrap |
| **RQ3** | What does the rule layer change? | agreement with scenarios, missed required warnings, unnecessary warnings, consistency across seeds |
| **RQ4** | How do the thresholds trade off? | high-risk recall vs false-warning rate vs review rate (swept on validation, frozen for test) |

Results are filled in only after the policy freeze (`policy-v1.0`) and the single test run.
Until then the repository shows the pipeline, the guards and the tests, not invented numbers.

## Highlights

- **Leakage guard in code.** Every loader that reads labels or features calls
  `ppc.guard.assert_split_allowed`. The test split cannot be read unless the run config asks for
  it *and* the `policy-v1.0` tag exists (D-038).
- **Freeze before test.** Label scheme, splits and thresholds are hashed, tagged and logged in
  `docs/decisions.md` before the test split is touched (`scripts/freeze.py`).
- **No number typed by hand.** Thesis chapters and defence slides use placeholders such as
  `{{num:results/…json#key:fmt}}`. `python -m ppc.thesis check` resolves them from `results/` and
  refuses validation-only or interim sources in results chapters (D-078).
- **Policy as data.** The YAML policy has a JSON schema, one unit test per rule and golden
  scenarios. A sandbox in the app lets you replay a post against edited thresholds without
  saving anything.
- **Image vs caption, side by side.** `/analyze` with the optional `compare` field returns the image view (M1), the caption
  view (M2) and the combined view separately. The report shows where the two views disagree only
  when both views exist (D-072).
- **Uploads are never stored.** The API keeps the image in memory, never writes it to disk and
  never logs it. An automated ops check scans the logs for a marker to prove it (D-061).
- **Reproducible end to end.** Hydra configs, fixed seeds, the commit SHA, at least 3 seeds per
  model, results JSON in `results/` and local MLflow tracking.

## The app

React app with two separate areas (D-073):

| Area | Routes | For whom |
|------|--------|----------|
| **User area** | `/` check a post · `/report` · `/checks` (opt-in history) · `/how` | someone about to post |
| **Research area** | `/research/*`: models, evaluation, datasets, policy rules + sandbox, research check, check details, settings | the examiner and the author |

Design rules the UI follows:
- The reason comes before the score.
- Colour is never the only signal (icon + word).
- Detector predictions stay visibly separate from the policy recommendation.
- Only the thesis's three actions are ever shown.
- Progress steps are real steps, not invented percentages.
- The API serves the **mock detector** (`mock: true`, D-041) or the clearly labelled **interim
  M1 model** (D-049). Either way, the app says so.

## Screenshots

Taken from the live Azure staging app on 2026-12-10. The post is a **synthetic drawing** (no real
person, no real photo). The scores come from the **interim image-only model**
`interim-m1-clip-b32-v0.1` (D-049): it is demo-only and **not a thesis result**. The caption-only
and combined views say "not available" because M2–M4 wait for the frozen thesis labels.

### User area

| Check a post | Draft ready to check |
|:---:|:---:|
| <a href="docs/screenshots/check-empty.png"><img src="docs/screenshots/check-empty.png" alt="Empty check page" width="420"></a> | <a href="docs/screenshots/check-filled.png"><img src="docs/screenshots/check-filled.png" alt="Image and caption added, with a draft preview" width="420"></a> |
| Add one photo and one caption. The image is checked in memory and never stored. | A preview shows the draft. History is opt-in and keeps only scores and the recommendation. |

**Privacy report.** The recommendation comes first, then "Things to check": one card per category
above its threshold, with where it was seen and the policy's reason. A Details card keeps the
rest in four tabs: (1) what the detector predicted, with the threshold marked on each bar and the
categories below it folded; (2) which written rules fired and why; (3) image-only vs caption-only
vs both; (4) how the recommendation was made, step by step (D-119). No photo at hand? The home page
offers invented example posts drawn in the browser.

<p align="center"><img src="docs/screenshots/report.png" alt="Full privacy report" width="760"></p>

| My Checks (opt-in history) | How It Works |
|:---:|:---:|
| <a href="docs/screenshots/my-checks.png"><img src="docs/screenshots/my-checks.png" alt="My Checks, empty state" width="420"></a> | <a href="docs/screenshots/how-it-works.png"><img src="docs/screenshots/how-it-works.png" alt="How It Works page" width="420"></a> |
| Metadata only, auto-deleted after 30 days, deletable by the user. | The four steps, the three recommendations, what happens to your data, and the limits. |

### Research area

| Models | Evaluation |
|:---:|:---:|
| <a href="docs/screenshots/research-models.png"><img src="docs/screenshots/research-models.png" alt="Models page with the detector table and served-model card" width="420"></a> | <a href="docs/screenshots/research-evaluation.png"><img src="docs/screenshots/research-evaluation.png" alt="Evaluation page" width="420"></a> |
| M1–M4 and which of them the API serves; the served model's validation card, read from committed files. | Thesis evaluation (Phase 5). Until the run exists, it says "not available yet" and shows the command. |

| Datasets | Policy rules |
|:---:|:---:|
| <a href="docs/screenshots/research-datasets.png"><img src="docs/screenshots/research-datasets.png" alt="Datasets page with FineViP and PRISM audits" width="420"></a> | <a href="docs/screenshots/research-policy.png"><img src="docs/screenshots/research-policy.png" alt="Policy rules table" width="420"></a> |
| FineViP and PRISM audits from the committed Phase 1 reports. No images or captions. | Every rule of the served policy: category, condition, action, reason and source. |

| Policy sandbox | Research check |
|:---:|:---:|
| <a href="docs/screenshots/policy-sandbox.png"><img src="docs/screenshots/policy-sandbox.png" alt="Policy sandbox with score sliders and draft thresholds" width="420"></a> | <a href="docs/screenshots/research-check.png"><img src="docs/screenshots/research-check.png" alt="Research check with detector and policy switches" width="420"></a> |
| Move the scores and thresholds and replay the policy. Nothing is saved. | Choose a detector (M1–M4) and switch the policy off to see the model-only baseline. |

| Settings | Dark mode | Phone (390 px) |
|:---:|:---:|:---:|
| <a href="docs/screenshots/research-settings.png"><img src="docs/screenshots/research-settings.png" alt="Settings page" width="280"></a> | <a href="docs/screenshots/check-dark.png"><img src="docs/screenshots/check-dark.png" alt="Check page in dark mode" width="280"></a> | <a href="docs/screenshots/check-mobile.png"><img src="docs/screenshots/check-mobile.png" alt="Check page on a phone" width="140"></a> |

## Tech stack

| Layer | Tools |
|-------|-------|
| Research | Python 3.11, `uv`, PyTorch, CLIP / text encoders, scikit-learn calibration, Hydra, MLflow, pandas / Parquet |
| Policy | YAML + pydantic v2 schema, deterministic engine, golden scenario tests |
| API | FastAPI, ONNX Runtime (interim model), opt-in metadata-only SQLite history (D-065) |
| Web | React 19, TypeScript (strict), Vite, MUI, SCSS, React Router, TanStack Query, Axios, React Hook Form + Zod, Recharts |
| Quality | ruff, pytest, ESLint + Prettier, Vitest + React Testing Library, Playwright E2E |
| Infra | Azure Container Apps (scale to zero), ACR, Blob Storage, static website, Bicep, GitHub Actions with OIDC (no stored secrets), region Sweden Central |
| Writing | Markdown chapters → Word, Markdown slides → PowerPoint (pandoc), numbers resolved from `results/` |

Every library and tool, with where it is used and why: [`docs/technical.html`](docs/technical.html).

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/), Node.js (LTS), and optionally Docker.

```bash
uv sync --extra data
```

```bash
uv run pytest
```

```bash
uv run uvicorn ppc.api.main:app --reload
```

The API runs on :8000 with `/analyze`, `/policy`, `/policy/simulate`, `/results`, `/datasets` and `/version`.

```bash
cd web && npm ci && npm run dev
```

The web app runs on :5173 and uses `VITE_API_BASE_URL` (default `http://localhost:8000`).

Fully offline demo (web on :8080, API on :8000):

```bash
docker compose -f docker/compose.yaml up --build
```

Optional metadata-only history (time, model, policy version, action, scores; never the image or caption):

```bash
PPC_HISTORY_DB=.ppc/history.sqlite uv run uvicorn ppc.api.main:app --reload
```

Checks that CI runs:

```bash
uv run ruff check . && uv run ruff format --check .
```

```bash
cd web && npm run lint && npm test && npm run typecheck && npm run build
```

```bash
cd web && npm run e2e -- --trace off
```

Every command, with its purpose, is listed in [`CLAUDE.md`](CLAUDE.md#commands). Every thesis
table and figure has its command and tag in [`docs/reproduce.md`](docs/reproduce.md).

**Deployment:**
- Run the one-time `infra/bootstrap-azure.sh <owner/repo>` (see the Phase 0 page, "Azure bootstrap").
- After that, every push to `master` deploys staging.
- A `v*` tag deploys production after a manual approval. Release rules: `python -m ppc.ops.release_check` (D-059).

## Reproducibility rules

1. **Freeze before you test.** Labels, splits and thresholds are frozen (hash + Git tag +
   decisions-log entry) before the test split is used. Tuning uses validation only.
2. **Same splits, posts and features** for M1–M4.
3. **Rules stay outside the model.** No language model in the decision path.
4. **One policy file**, read by both the evaluation and the API.
5. **No number typed by hand.** Every table and figure is generated from `results/`.
6. **Every run is reproducible:** a config, a fixed seed and the commit SHA, with at least 3 seeds per model.
7. **Synthetic and real data are reported separately**, with threats to validity stated.

Every methodological choice is logged with a date, a reason and a status in
[`docs/decisions.md`](docs/decisions.md) (D-001 onward).

## Privacy by design

- **No data in Git.** No images, model weights or raw datasets, only manifests (id, url, labels,
  split, sha256) and the label-mapping table. Weights live in Azure Blob `models/`.
- **Only public or synthetic data,** used under its access conditions. No posts are collected from
  real people.
- **Uploads stay in memory.** No temp files, no request-body logging, no image hashes. The API
  logs only method, path, status and latency.
- **Opt-in history stores metadata only.** It keeps a 30-day retention and the user can delete it.
  It never stores the image, the caption or any fingerprint of either.
- **Automated checks.** The ops-check workflow verifies `no-store` headers, CORS, no echo of
  uploads and HTTPS, scans the logs, and runs a load test.

This project claims **data minimisation and storage limitation by design**. It does not claim
legal compliance with any regulation.

## Roadmap and status

The full interactive roadmap is in [`docs/phases/index.html`](docs/phases/index.html). Open it in a
browser for the architecture and one page per phase with diagrams, tasks, gate, decisions and a
defence question bank. The roadmap covers 42 weeks at about 18 h/week. The app is capped at about
15% of the hours, because the science comes first.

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

Status values: `planned` → `current` → `done`. This table, the roadmap page and each phase page
must agree. `uv run pytest` fails otherwise (see `scripts/check_phase_docs.py`).

Several phases run in parallel for the parts that need no frozen data:
- **P2** (D-036): code and the FineViP image-encoder pilot now. The M1–M4 train → calibrate →
  predict chain is built and tested on synthetic features (D-093); real runs after `splits-v1`.
- **P1** additions from the supervisor plan (D-094): Krippendorff's α, human action labels for RQ3,
  100 policy scenarios, near-duplicate and licence audit.
- **P5** (D-052): bootstrap, the evaluation runner with its test-split refusals, and the table
  generator, tested on synthetic scores.
- **P6** (D-058): prod release rules, cost guardrails and the ops-check workflow.
- **P7** (D-074): chapters in `thesis/`.
- **P8** (D-079): drill sheet, slides and a recorded demo.

The single test run waits for `policy-v1.0`.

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

### Live model in Azure (interim, D-049/D-050)

Until the thesis labels are frozen, the deployed app serves an **interim image-only model**:
CLIP ViT-B/32 with calibrated logistic heads, trained on FineViP train/val. The UI labels it
clearly, and it is **not a thesis result**. Requests for M2–M4 get HTTP 409 ("needs the thesis
labels"). The model is trained in `colab/03_interim_model.ipynb`, published as a GitHub
pre-release, uploaded hash-checked to Blob `models/<name>/`, and selected in
`configs/serving.yaml`. Without a model there, the API keeps the mock detector.

## Repository layout

```
configs/   Hydra configs, one per experiment; pipeline.yaml; serving.yaml
data/      manifests and label mapping (no images)
policy/    rules.yaml, schema, golden scenarios
src/ppc/   data · labels · features · models · policy · evaluation · explain · api · ops · thesis · defence
results/   saved metrics (JSON) and figures
web/       React 19 + TypeScript app: user check + report, research area
tests/     pytest (incl. README ↔ roadmap ↔ phase-page consistency)
colab/     generated Colab notebooks, setup.sh, push_results.sh
kaggle/    the same notebooks for Kaggle (generated by scripts/build_notebooks.py)
tools/     annotator.html: offline, blind, keyboard-driven annotation tool
docker/    Dockerfiles and compose file (offline demo)
infra/     Azure Bicep + one-time OIDC bootstrap
docs/      phases/ (interactive pages), decisions.md, reproduce.md, colab.html, technical.html, annotation guide + schema, weekly/, screenshots/
thesis/    chapters (Markdown → Word), thesis.yaml, references.bib
defence/   slides (Markdown → PowerPoint), demo script
scripts/   pipeline runner, docs/notebook builders, freeze, consistency checks
.claude/   Claude Code project agents and skills
```

Phase pages from Phase 1 on are generated from `docs/phases/_src/`
(`uv run python scripts/build_docs.py`). They are self-contained, so they open offline in the
defence room. They work in light and dark mode and down to 390 px wide.

## GPU work on Colab and Kaggle

No local GPU is needed. GPU stages run on Colab or Kaggle through thin notebooks. The notebooks
contain no logic: they only call the same pipeline stages as the laptop.

| Notebook | Runtime | Purpose |
|----------|---------|---------|
| [`colab/00_setup_check.ipynb`](colab/00_setup_check.ipynb) | CPU | clone at a REF, install locked deps, link Drive, run tests |
| [`colab/01_phase1_data.ipynb`](colab/01_phase1_data.ipynb) | CPU | FineViP + PRISM loading, link audit, image cache, mapping check + audit, annotation sheets, agreement → reference → validation → splits |
| [`colab/02_phase2_detectors.ipynb`](colab/02_phase2_detectors.ipynb) | T4 GPU | features, M1–M4 training, calibration |
| [`colab/03_interim_model.ipynb`](colab/03_interim_model.ipynb) | T4 GPU | interim M1 for the live demo: train → bundle → parity check → publish |
| [`colab/99_end_to_end.ipynb`](colab/99_end_to_end.ipynb) | T4 GPU | every stage of `configs/pipeline.yaml` |

The same five notebooks exist for Kaggle in [`kaggle/`](kaggle/) (Kaggle Secrets, no Drive, storage `/kaggle/working/ppc`).

```bash
python scripts/run_pipeline.py --list
```

```bash
python scripts/run_pipeline.py --phase 1
```

`--list` shows each stage's status, the same on the laptop, Colab and Kaggle. `--phase` runs one
phase and skips finished stages. Large files stay on Google Drive (Colab) or `/kaggle/working/ppc` (Kaggle). Results come back as a
`colab/results-…` branch and a pull request. Guide: [`docs/colab.html`](docs/colab.html).

## Thesis and defence tooling

```bash
uv run python -m ppc.thesis check
```

```bash
uv run python -m ppc.thesis build
```

```bash
uv run python -m ppc.thesis build --config defence/slides.yaml
```

```bash
uv run python -m ppc.defence.bank --out defence/build/question-bank.md
```

```bash
cd web && npm run demo:record
```

These commands, in order:
1. Resolve placeholders and check the chapters for errors.
2. Build the thesis `.docx` with pandoc.
3. Build the defence slides `.pptx` with the same numbers rule.
4. Write a drill sheet from every phase's question bank.
5. Record a demo video as a fallback for the defence.

The university Word/PowerPoint templates hold personal data. They stay local and are git-ignored.

## Working with Claude Code

[`CLAUDE.md`](CLAUDE.md) holds the project rules. The project skills in `.claude/skills/` run the
phase lifecycle:

| Skill | Use it when |
|-------|-------------|
| `/phase-start <n>` | opening a phase: branch, phase page, roadmap + README status |
| `/phase-complete <n>` | closing a phase: gate check, README + HTML docs updated, tag |
| `/defence-questions <n>` | writing or extending a phase's defence question bank |
| `/freeze-artifact <what>` | freezing labels, splits, policy or results (hash + tag + log) |
| `/experiment-run <config>` | running one configured, seeded experiment and saving results |
| `/weekly-note` | writing the weekly supervisor note |

The project agents in `.claude/agents/` are `methodology-reviewer`, `privacy-reviewer`,
`phase-doc-writer`, `defence-examiner` and `azure-devops`.

---

<sub>Research prototype for a master's thesis. Not intended for production moderation decisions.
No license has been chosen yet. Please ask before reusing the code.</sub>
