# Decisions log

Every choice that shapes the method is recorded here with its reason. This file feeds the
methodology chapter. Status: **open** → **decided** → (rarely) **revised**, never deleted.

| ID | Date | Decision | Reason | Status |
|----|------|----------|--------|--------|
| D-001 | 2026-11-28 | One monorepo: research code, policy, API, web app | One commit = one consistent state of experiments and demo | decided |
| D-002 | 2026-11-28 | Python 3.11 + uv lockfile; Node 22 + npm lockfile | Same results on any machine; CI installs from lockfiles only | decided |
| D-003 | 2026-11-28 | Rules live outside the model (YAML + rule engine) | Reviewed studies show models follow privacy rules poorly (thesis Ch. 1) | decided |
| D-004 | 2026-11-28 | Evaluation set = PRISM subset + self-written scenario set | No dataset has labelled real image–caption posts | decided |
| D-005 | — | Compute for fine-tuning: own GPU / university cluster / Colab+Kaggle | Fine-tuning needs a GPU | **open** |
| D-006 | — | Target categories (start: 11 FineViP categories) | Must map safely to PRISM attributes | **open** (closes W8) |
| D-007 | 2026-11-28 | Demo hosted on Azure (Container Apps + Storage static website), deployed by GitHub Actions with OIDC. Training/evaluation stay offline. Images processed in memory only, never stored; EU region; telemetry without payloads | Supervisor/examiners can open the demo from anywhere; deployment risk retired in week 2; plan v1 said "no cloud" because of image privacy — the no-storage design keeps that guarantee | decided, **confirm with supervisor** |
| D-008 | 2026-11-29 | Web frontend served from the storage account static website (swedencentral) instead of Azure Static Web Apps | The student subscription policy only allows Germany West Central, Belgium Central, Sweden Central, France Central, Switzerland North; Static Web Apps is not offered in any of them | decided |
| D-008 | — | Second annotator for the agreement check | Label reliability (Cohen's κ) | **open** |
| D-009 | — | English-only captions | Encoders and scenario set are English | **open** (confirm) |
| D-010 | — | Exact hand-in and defence dates (2028) | Fixes the buffer | **open** |
