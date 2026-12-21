---
name: experiment-run
description: Run one configured, seeded experiment (training, calibration, evaluation, threshold sweep) reproducibly with Hydra + MLflow and save results JSON to results/. Use for any model training or evaluation run from P2 on, instead of ad-hoc scripts or notebooks.
---

# Run an experiment

Argument: the module and Hydra-style `key=value` overrides on `configs/train/base.yaml`
(e.g. `python -m ppc.models.train --models M4 seeds=[0] search.hidden=[0]`). The composition is
done by `ppc.models.config` (Hydra itself is not in CI); every override is saved with the result.

## Before running
- The config exists and fully describes the run (data manifest version, model, encoder,
  head, loss weighting, lr, epochs, seed, split). No values hard-coded in Python.
- Splits/labels used are frozen (tags `splits-v1`, `labels-v1`) and the manifest hash check
  passes.
- `split=test` is refused unless tag `policy-v1.0` exists and the run is a final evaluation;
  each final model is evaluated on test **once** — check `results/` for an existing test run.
- Choose compute: CPU for frozen-feature baselines and policy work; GPU (D-005) for
  fine-tuning and feature extraction. GPU runs go through a stage in `configs/pipeline.yaml`
  and the generated notebooks (`colab/02_phase2_detectors.ipynb` or the same file in `kaggle/`,
  D-024, docs/colab.html); give the user the notebook + REF to run, do not run it blind.
  Results come back via a `colab/results-…` PR.
- Test-split scores exist only through the Phase 5 stages `features.test` →
  `models.predict.test` (own cache entry and summary, D-100), after tag `policy-v1.0`.

## Run
- Prefer the pipeline stage (`python scripts/run_pipeline.py --stages models.train …`) or
  `uv run python -m ppc.models.<train|calibrate|predict> [key=value …]`. The entry point logs
  to MLflow when installed (`mlruns/`, local) and writes JSON under `results/p2/…` with the
  resolved config, overrides, seed, commit SHA, dirty-tree flag, manifest hashes, split and
  metrics (`ppc.runtime.provenance`).
- Multi-seed: seeds 0–2 come from `seeds: [0, 1, 2]` in the config (grid at seed 0, D-093);
  aggregate with `ppc.evaluation.run` (mean over seeds; cluster bootstrap over persons,
  2,000 resamples, 95% CI, D-053; exact McNemar as secondary test, D-094e).
- The caption keyword baseline KW (D-095) is scored by `ppc.models.keyword` as its own row:
  never call it a trained model or M2.

## After
- Sanity-check the metrics (no NaN, class counts match the manifest, macro-F1 within a
  plausible range); if something looks off, investigate before reporting.
- If the run produces a thesis table/figure, add/refresh its builder in `scripts/` and its
  row in `docs/reproduce.md`.
- Commit configs, code and small results JSON (never weights or data). Report the run
  name, key metrics with CIs, and the path of the results file.
