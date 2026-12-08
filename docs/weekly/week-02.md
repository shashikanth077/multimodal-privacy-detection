# Week 02 — 2026-12-08 (hours: __ / 18)

**Done**
- Phase 3 complete (early, parallel, D-039): Check-a-post + Result screens on the mock API,
  live on staging and verified end to end against Azure; contract drift test; uploads in
  memory only (D-042); D-012 permissions hardened and migrated.
- Staging outage (bootstrap re-deployed a placeholder over the API) found, fixed and guarded
  by a stronger smoke test (D-045).
- Phase 2 code foundation: test-split guard (D-038), metrics, encoders, feature cache, pilot.

**Next**
- Phase 1 critical path (only you): commit `configs/data/prism.yaml`, run Colab notebook 01
  to `finevip.images`, decide D-006 categories with the supervisor, start annotating.
- Phase 4 engine code in parallel (rule engine, schema, tests; thresholds wait for models).

**Blocked / questions for supervisor**
- D-006 target categories — proposal matrix on the Phase 1 page (step 1.10).
- D-021 (FineViP official split) and D-043 ("policy off" baseline) to confirm.

**Decisions taken**
- D-039 to D-045
