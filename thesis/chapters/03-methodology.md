<!-- Drafted W11–W15 (data, labels, detectors) and W19–W22 (policy). Source: docs/decisions.md —
cite the decision for every choice; the decision's reason is the justification. -->

# Methodology

## Research design

<!-- RQ1–RQ4 → method → measure. Freeze-before-test procedure (rule 1, D-038, D-057). -->

## Data

<!-- FineViP (unit: image) and PRISM (unit: post/person), scenario set (synthetic); access conditions;
link audit; no real people's posts collected. Phase 1 page; decisions D-006, D-020, D-037.
Wording: captions written by the researcher (synthetic scenarios, any author-captioned subset)
are "controlled captions", never authentic user captions; PRISM is synthetic and reported
separately (rule 7). -->

## Label scheme and annotation

<!-- Target categories, risk tiers, mapping table, second annotator + Cohen's kappa. -->

## Splits

<!-- By person for PRISM, by image for FineViP; hashes and tags labels-v1 / splits-v1. -->

## Detectors

<!-- M1 image-only, M2 text-only, M3 late fusion, M4 early fusion; encoders (pilot, D-037);
same splits, posts and features for all four (rule 2); seeds. -->

## Calibration

<!-- Temperature / isotonic on validation; ECE with 10 bins (D-055). -->

## Policy layer

<!-- Written YAML policy, deterministic engine, most severe wins, three actions (D-071);
cost-weighted thresholds on validation (D-046), uncertain band (D-047); freeze policy-v1.0. -->

## Evaluation design

<!-- Metrics per RQ, cluster bootstrap (D-053), paired comparisons + Holm (D-054),
per-detector thresholds (D-056), single test run (D-057). -->
