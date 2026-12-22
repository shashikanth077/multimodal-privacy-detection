# Reproduce

Every thesis table and figure is rebuilt from `results/` with one command. This file grows
phase by phase; each entry names the command and the Git tag it was produced at.

## Setup (Phase 0)

```bash
uv sync                      # Python 3.11 env from uv.lock
uv run pytest                # API + (later) policy tests
cd web && npm ci && npm test # front-end tests
docker compose -f docker/compose.yaml up --build   # local demo: web :8080, API :8000
```

## Tables and figures

| Thesis item | Command | Tag |
|-------------|---------|-----|
| Staging deployment (Appendix: deployment) | push to `master` → `deploy.yml`; or `az deployment group create -g rg-ppc-staging -f infra/main.bicep -p env=staging` | `v0-setup` |
| FineViP raw manifest + load report + label inventory | `python scripts/run_pipeline.py --stages finevip.download finevip.build finevip.inventory` (Colab: `colab/01_phase1_data.ipynb`) | generated at `7835608` from FineViP `5e62cb6` (P1, W3) |
| PRISM raw manifest + pairing report | `uv run python -m ppc.data.prism build <prism_dir> data/manifests/prism_raw.parquet` | — (P1, W3) |
| Interim M1 model v0.1 (served since 2026-12-08; demo only, not a thesis result) and its harmless-image report | `python scripts/run_pipeline.py --stages interim.encoder interim.features interim.baseline` (`configs/interim/v0.1.yaml`) | release `model-interim-m1-clip-b32-v0.1` |
| Interim M1 model v0.2 (D-084): harmless negatives, share-weighted calibration, capped thresholds; metrics, `harmless.json`, generated `policy/rules.interim-v0.2.yaml`, bundle | `python scripts/run_pipeline.py --stages privacyalert.download privacyalert.inspect` → fill `configs/data/privacyalert.yaml` (D-087) → `python scripts/run_pipeline.py --stages interim.encoder_release privacyalert.csv benign.build benign.images interim.features_v02 interim.train interim.bundle interim.verify` (needs `data/raw/benign/benign.csv`; Colab: `colab/03_interim_model.ipynb`); publish: `interim.publish` | release `model-interim-m1-clip-b32-v0.2` |
| Harmless cap and share comparison (D-089): v0.1 re-scored on the v0.2 validation set; v0.3 = v0.2 with a 5% cap; v0.4 = v0.3 with share 0.25; v0.5 = v0.3 without share weighting | `python scripts/run_pipeline.py --stages interim.audit_v01 interim.train_v03 interim.train_v04 interim.train_v05` (after the v0.2 row; Colab: `colab/03_interim_model.ipynb` step 6b) | not published |
| Served interim model v0.4 (D-090): bundle, serve-path parity, release, generated `policy/rules.interim-v0.4.yaml` | `python scripts/run_pipeline.py --stages interim.train_v04 interim.bundle_v04 interim.verify_v04 interim.publish` (after the v0.2 row; Colab/Kaggle: `03_interim_model.ipynb` steps 6b and 7) | release `model-interim-m1-clip-b32-v0.4` |
| Caption keyword baseline policy (D-095): `policy/rules.interim-v0.4-kw.yaml`; keyword score file (val) | `uv run python -m ppc.policy.generate --thresholds results/interim/v0.4/thresholds.json --config configs/interim/finevip_policy.yaml --version interim-0.4-kw --out policy/rules.interim-v0.4-kw.yaml`; `python scripts/run_pipeline.py --stages baseline.keyword` (= `ppc.models.keyword score --split val --manifest data/manifests/prism_final.parquet data/manifests/scenarios.parquet --like results/p2/scores/val/M1_seed0.parquet --seeds 0 1 2`; test: same with `--split test` after `policy-v1.0`); its table `baseline_KW_<source>` and the `per_category_<source>` table come from `evaluation.run` + `evaluation.tables` | word list `kw-1` |
| Ops evidence: privacy check, log scan, load test (deployment chapter) | GitHub Actions → "Ops check (load + privacy)" (environment staging/prod) → artifact `results/p6/{privacy,logscan,load}_<env>.json`; locally `uv run python -m ppc.ops.privacy_check <api>` / `ppc.ops.load_test <api>` | `app-v1.0` |
| M1–M4 on frozen features (D-093): search, 3 seeds, calibration, M3 fusion, val score files, thresholds per detector | `python scripts/run_pipeline.py --stages features.extract models.train models.calibrate models.predict policy.sweep evaluation.val` (needs `prism_final.parquet` from labels-v1/splits-v1 and the D-030 encoders); outputs `results/p2/{search,train,calibration,scores,val_scores}/`, `results/p4/thresholds/<M>.json` | `models-v1` (not yet) |
| Agreement with α (D-094a), action agreement + RQ3 reference (D-094b), scenario coverage (D-094c), audit with near-duplicates and licences (D-094d) | `python scripts/run_pipeline.py --stages data.audit labels.agreement actions.agreement actions.reference scenarios.check scenarios.build`; outputs `results/p1/{audit,agreement,action_agreement,scenarios_check}.json` | `labels-v1` (not yet) |
| Five-category mapping check, FineViP audit with target-category counts, PRISM eligibility, blank v2 sheets, pilot ids, scenario plan (D-096, D-097) | `python scripts/run_pipeline.py --stages labels.check data.audit annotate.sheet annotate.pilot actions.sheet` (audit near-duplicates need the cached images: own machine); outputs `results/p1/{mapping_check,audit,prism_eligibility}.json`, `data/annotations/{sheet_a_blank.csv,pilot/}`; scenarios: `ppc.policy.scenarios plan … --per-cell 2 --harmless 20` | `labels-v1` (not yet) |
| Pilot agreement, validation report (D-092, D-097) | `python scripts/run_pipeline.py --stages pilot.agreement` (needs `pilot/pilot_a.csv`, `pilot/pilot_b.csv`); `--stages labels.validate` after the reference; outputs `results/p1/{pilot_agreement,validation}.json` | `labels-v1` (not yet) |
| Pilot prevalence and power check (D-020, D-102) | `python scripts/run_pipeline.py --stages labels.power` (needs `pilot/pilot_a.csv`, `pilot/pilot_b.csv`); output `results/p1/power.json` | before `splits-v1` |
| Practice scores, annotator statistics, drift, reason codes (D-118) | `python scripts/run_pipeline.py --stages practice.score labels.quality_a labels.drift labels.quality_b labels.reasons`; outputs `results/p1/{practice_a,practice_b,quality_a,quality_b,drift,conflict_reasons}.json` | `labels-v1` (not yet) |
| Data card (D-118) | `python scripts/run_pipeline.py --stages labels.datacard` after `splits.finalize`; output `results/p1/data_card.md` | `splits-v1` (not yet) |
| _(tables and figures added from Phase 1)_ | | |
