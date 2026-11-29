---
name: experiment-run
description: Run one configured, seeded experiment (training, calibration, evaluation, threshold sweep) reproducibly with Hydra + MLflow and save results JSON to results/. Use for any model training or evaluation run from P2 on, instead of ad-hoc scripts or notebooks.
---

# Run an experiment

Argument: a Hydra config name under `configs/` plus overrides (e.g.
`model=m4_early seed=1 encoder.finetune=true`).

## Before running
- The config exists and fully describes the run (data manifest version, model, encoder,
  head, loss weighting, lr, epochs, seed, split). No values hard-coded in Python.
- Splits/labels used are frozen (tags `splits-v1`, `labels-v1`) and the manifest hash check
  passes.
- `split=test` is refused unless tag `policy-v1.0` exists and the run is a final evaluation;
  each final model is evaluated on test **once** — check `results/` for an existing test run.
- Choose compute: CPU for frozen-feature baselines and policy work; GPU (D-005) for
  fine-tuning. GPU runs go through a stage in `configs/pipeline.yaml` and the Colab notebook
  `colab/02_phase2_detectors.ipynb` (D-024, docs/colab.html); give the user the notebook +
  REF to run, do not run it blind. Results come back via a `colab/results-…` PR.

## Run
- `uv run python -m ppc.<module> <config> <overrides>` — the entry point must log to MLflow
  (`mlruns/`, local) and write `results/<phase>/<run-name>/metrics.json` containing: config,
  seed, commit SHA, dirty-tree flag, data manifest hashes, split, metrics, timestamps.
- Multi-seed: run ≥3 seeds (`-m seed=0,1,2`) and aggregate with the evaluation module
  (mean + bootstrap 95% CI over posts, ≥1000 resamples).

## After
- Sanity-check the metrics (no NaN, class counts match the manifest, macro-F1 within a
  plausible range); if something looks off, investigate before reporting.
- If the run produces a thesis table/figure, add/refresh its builder in `scripts/` and its
  row in `docs/reproduce.md`.
- Commit configs, code and small results JSON (never weights or data). Report the run
  name, key metrics with CIs, and the path of the results file.
