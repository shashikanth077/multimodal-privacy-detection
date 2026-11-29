# data/

Only **manifests** and the **label mapping table** live here — never images, never raw
dataset dumps (`.gitignore` enforces this; see CLAUDE.md "Privacy & data rules").

| Path | What | Written by |
|------|------|-----------|
| `label_mapping.csv` | every source label → target category or excluded, with unit, tier, reason | by hand, validated by `ppc.labels.mapping` |
| `manifests/*.parquet` | one row per item: id, group, URL, image SHA-256, caption, labels, split | `ppc.data.manifest` / `ppc.data.split` |
| `manifests/*.parquet.sha256` | recorded hash, checked at every load | `manifest.record_hash` |
| `frozen/` + `FROZEN.md` | hash lists of frozen versions (`labels-v1`, `splits-v1`) | `/freeze-artifact` |
| `images/` (git-ignored) | local image cache for feature extraction, keyed by SHA-256 | your machine only |
