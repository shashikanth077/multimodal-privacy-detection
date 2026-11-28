# Decisions log

Every choice that shapes the method is recorded here with its reason. This file feeds the
methodology chapter. Status: **open** → **decided** → (rarely) **revised**, never deleted.

| ID | Date | Decision | Reason | Status |
|----|------|----------|--------|--------|
| D-001 | 2026-11-28 | One monorepo: research code, policy, API, web app | One commit = one consistent state of experiments and demo | decided |
| D-002 | 2026-11-28 | Python 3.11 + uv lockfile; Node 22 + npm lockfile | Same results on any machine; CI installs from lockfiles only | decided |
| D-003 | 2026-11-28 | Rules live outside the model (YAML + rule engine) | Reviewed studies show models follow privacy rules poorly (thesis Ch. 1) | decided |
| D-004 | 2026-11-28 | Evaluation set = PRISM subset + self-written scenario set | No dataset has labelled real image–caption posts | decided |
| D-005 | 2026-11-29 | Compute for fine-tuning: Kaggle (primary, ~30 GPU h/week free) + Colab (backup); CPU laptop for frozen-feature baselines and policy work | Free, no setup; Azure credit stays reserved for the demo | decided |
| D-006 | — | Target categories (start: 11 FineViP categories) | Must map safely to PRISM attributes | **open** (closes W8) |
| D-007 | 2026-11-28 | Demo hosted on Azure (Container Apps + Storage static website), deployed by GitHub Actions with OIDC. Training/evaluation stay offline. Images processed in memory only, never stored; EU region; telemetry without payloads | Supervisor/examiners can open the demo from anywhere; deployment risk retired in week 2; plan v1 said "no cloud" because of image privacy — the no-storage design keeps that guarantee | decided; supervisor approved 2026-11-29. Residual risk: platform ingress/storage metrics may record client IPs |
| D-008 | — | Second annotator for the agreement check | Label reliability (Cohen's κ) | **open** |
| D-009 | 2026-11-29 | English-only captions | Encoders and scenario set are English; stated as a threat to validity | decided (supervisor confirmed) |
| D-010 | — | Exact hand-in and defence dates (2028) | Fixes the buffer | **open** |
| D-011 | 2026-11-29 | Web frontend served from the storage account static website (`$web`, swedencentral) instead of Azure Static Web Apps (was numbered D-008 by mistake; renumbered) | The student subscription policy only allows Germany West Central, Belgium Central, Sweden Central, France Central, Switzerland North; Static Web Apps is not offered in any of them. Consequences: CSP moved to a `<meta>` tag in the built page; `frame-ancestors` and `nosniff` cannot be set (residual risk); `$web` shares the account with the private `models/` container (residual risk) | decided |
| D-012 | 2026-11-29 | Phase 0 closed with two infra hardening items carried to P3 (must be done before any image passes through the web app): (a) scope the deployer's Storage Blob Data Contributor from the resource group to the `$web` container, granted in Bicep; (b) constrain RBAC Administrator so it can only assign AcrPull / Storage Blob Data Reader. Optional: separate storage account for the web build | Privacy review at the P0 gate: not least privilege, but no exposure of user data in P0 because no upload endpoint exists yet | decided, **due P3** |
| D-013 | 2026-11-29 | Default branch is `master`; deploy workflow triggers on `master` (and `main`) | Repository was created with `master`; renaming brings no research value | decided |
| D-014 | 2026-11-29 | GitHub OIDC federated credentials trust both the name-based subject (`repo:owner/repo:environment:<env>`) and the ID-based subject (`repo:owner@id/repo@id:environment:<env>`) | GitHub now issues ID-based subjects for this repository; both stay restricted to the two environments | decided |
