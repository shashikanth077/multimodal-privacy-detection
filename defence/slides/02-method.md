<!-- ~5 min. Cite decisions on the speaker notes, not on the slide. -->

# Method

## Data and labels

- FineViP (images) and PRISM (posts), public, under their access conditions; synthetic scenario set
- Splits by person (PRISM) and by image (FineViP); frozen before any test use

## Four detectors, one policy

- M1 image-only · M2 text-only · M3 late fusion · M4 early fusion — same splits, posts, features
- Calibrated scores → written YAML policy → no warning · specific warning · request for review
- No language model in the decision path; same input → same action and reason

## Evaluation design

- Thresholds tuned on validation only; policy frozen as `policy-v1.0`; one test run
- Cluster bootstrap intervals; paired comparisons with Holm correction
