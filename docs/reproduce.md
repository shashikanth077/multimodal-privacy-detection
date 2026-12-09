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
| Interim M1 model (demo only, not a thesis result): metrics, thresholds, generated policy, bundle | `python scripts/run_pipeline.py --stages interim.encoder interim.features interim.train interim.bundle interim.verify` (Colab: `colab/03_interim_model.ipynb`); publish: `colab/publish_model.sh` → "Publish model" workflow | release `model-interim-m1-clip-b32-v0.1` |
| Ops evidence: privacy check, log scan, load test (deployment chapter) | GitHub Actions → "Ops check (load + privacy)" (environment staging/prod) → artifact `results/p6/{privacy,logscan,load}_<env>.json`; locally `uv run python -m ppc.ops.privacy_check <api>` / `ppc.ops.load_test <api>` | `app-v1.0` |
| _(tables and figures added from Phase 1)_ | | |
