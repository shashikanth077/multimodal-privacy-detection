---
name: freeze-artifact
description: Freeze a research artefact (label scheme, splits, models, policy thresholds, results) so it provably cannot change after the test set is used — hash it, record the hash, log the decision, and create the Git tag. Use at every gate that freezes something (labels-v1, splits-v1, models-v1, policy-v1.0, results-v1).
---

# Freeze an artefact

Argument: what to freeze — `labels`, `splits`, `models`, `policy` or `results` — and the
version (default `v1`; policy uses `v1.0`).

## Preconditions
- Working tree clean; CI green; `methodology-reviewer` has no blockers for this artefact.
- `policy`: thresholds were chosen on the **validation** split with the documented cost
  function; the test split has not been read by any committed code path (grep for
  `split: test` / `"test"` loaders and check `git log`). If unsure, stop and ask.
- `results`: only after `policy-v1.0` exists.

## Steps
1. Compute SHA-256 of every file that defines the artefact:
   - labels → `data/label_mapping.csv`, the adjudicated `data/annotations/reference.csv`,
     `data/annotations/actions/reference.csv`, `src/ppc/labels/taxonomy.py` and
     `docs/annotation-guide.md` (schema `post-labels-v2`, D-096/D-097);
     splits → `data/manifests/*_final.parquet` + `results/p1/splits_report.json`;
   - models → the exported weights (hash locally; weights live in Azure Blob, not Git) +
     their configs; policy → `policy/rules.yaml` + schema + the caption word list `policy/baselines/caption_keywords.yaml` (thesis baseline KW, D-095); results → `results/**/*.json`.
2. Write `data/FROZEN.md` (append a section): artefact, version, date, commit, files with
   hashes, and the command that verifies them
   (`sha256sum -c data/frozen/<artefact>-<version>.sha256`). Save that `.sha256` file too.
3. Loaders must check the recorded hash at load time and fail loudly on mismatch — add or
   update that check and its test if missing.
4. `docs/decisions.md`: add a row "Froze <artefact> <version>" with date and reason.
5. Commit `data: freeze <artefact>-<version>` (or `policy:` / `eval:`), then create an
   annotated tag `<artefact>-<version>` (e.g. `splits-v1`, `policy-v1.0`) with the hash list
   in the message, and push the tag.
6. Report: tag name, commit, file count, and that the freeze is recorded in docs.
   The test-split guard reads Git tags; the generated notebooks fetch tags (D-100), so a
   pushed `policy-v1.0` unlocks the test stages on Colab and Kaggle too.

Never move or delete a freeze tag. A change after freezing is a **new version** (`v2`)
with a decision row explaining why — and if the test set was already used, that must be
stated as a threat to validity.
