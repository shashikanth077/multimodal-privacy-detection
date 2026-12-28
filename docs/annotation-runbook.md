# Annotation runbook — Phase 1, step by step

From a fresh laptop to the frozen `labels-v1` and `splits-v1`. The rules themselves (what each
category means, boundary cases, evidence, severity) are in
[`annotation-guide.md`](annotation-guide.md); this file is only the order of work and the
exact commands. Every step names **who** does it and **what file** it produces.

Commands are for PowerShell in the repository folder (e.g.
`C:\...\multimodal-privacy-detection`); they work the same in a Linux/macOS shell.

## Ground rules (read once, apply to every step)

1. **People label, never a model.** No AI chat, script or model may fill in a label, a
   severity or an action — not even as a "draft" to correct. The thesis measures detectors
   against *human* judgement; model labels would make every M1–M4 result meaningless.
2. **Annotator ids are exactly `A` and `B`** (and `adjudicated` for the joint adjudication).
   `pilot.agreement` and `labels.agreement` refuse two files with the same id: that is the
   check working, not a bug. Never bypass it with `--retest` — that flag is only for A's
   own drift retest (step 4).
3. **Independent.** A and B never see each other's file, the other's answers, model scores or
   policy output before both files are exported.
4. **Label only what the post shows** (its image and caption), never the PRISM profile.
5. **Never commit images.** Only CSV sheets and `results/p1/*.json` reports go into Git.
6. **The test split is never looked at** until the policy is frozen (`policy-v1.0`).
7. Sessions of **60–90 minutes** (about 100 posts), then a break.

## Step 0 · Set up the laptop (once)

| # | Who | Do | Check |
|---|---|---|---|
| 0.1 | A | `git checkout master` then `git pull origin master` | latest code |
| 0.2 | A | `uv sync --extra data` | installs pandas, huggingface-hub and the other P1 tools |
| 0.3 | A | `uv run python scripts/run_pipeline.py --stages prism.download` | `data\raw\PRISM` exists with the images |
| 0.4 | A | `uv run python -m ppc.labels.practice images data/raw/practice/images` | 14 PNG files in `data\raw\practice\images` |
| 0.5 | A | `git checkout -b feature/annotation-round-1` | the branch where your sheets go |

To hand results over at any point:

```powershell
git add data/annotations results/p1
git commit -m "data: add <what you added>"
git push -u origin feature/annotation-round-1
```

The annotation tool is `tools\annotator.html`: open it in Chrome or Edge (it works offline and
uploads nothing). It always needs three inputs: **1** the sheet (CSV), **2** the image folder,
**3** the annotator id. It autosaves in the browser; **Export CSV** writes the file.

## Step 1 · Practice set (A and B, separately) — about 20 min each

Purpose: both annotators apply the guide the same way before any real label is made (D-118).

| # | Who | Do | Output |
|---|---|---|---|
| 1.1 | A, B | Read `annotation-guide.md` once, especially the boundary rules | — |
| 1.2 | A | Tool: sheet `data\annotations\practice\practice_blank.csv`, images `data\raw\practice\images`, id `A`; label all 14; Export | save as `data\annotations\practice\practice_a.csv` |
| 1.3 | B | Same in B's own browser, id `B` | `data\annotations\practice\practice_b.csv` |
| 1.4 | — | `uv run python scripts/run_pipeline.py --stages practice.score` | `results\p1\practice_a.json`, `practice_b.json` |
| 1.5 | A + B | Read every miss with its explanation in `practice_key.csv`. **≥ 80% each** to go on; otherwise reread the guide and redo 1.2/1.3 | — |
| 1.6 | A | Commit and push (see Step 0) | — |

Do not open `practice_key.csv` before 1.4.

## Step 2 · Pilot, 40 posts (A and B, separately) — about 45 min each

| # | Who | Do | Output |
|---|---|---|---|
| 2.1 | A | Tool: sheet `data\annotations\pilot\pilot_a_blank.csv`, images `data\raw\PRISM`, id `A` | `data\annotations\pilot\pilot_a.csv` |
| 2.2 | B | Tool: sheet `pilot_b_blank.csv`, images `data\raw\PRISM`, id `B` | `data\annotations\pilot\pilot_b.csv` |
| 2.3 | — | `uv run python scripts/run_pipeline.py --stages pilot.agreement labels.power` | `results\p1\pilot_agreement.json`, `pilot\conflicts.csv`, `results\p1\power.json` |
| 2.4 | A + B | For each row of `pilot\conflicts.csv`, find the guide sentence that caused it; sharpen the guide and add a line to its change list | revised guide |
| 2.5 | A | Read `power.json`: a category flagged with fewer than 20 projected validation positives is a risk to record and decide on (D-020) | decision note |
| 2.6 | A | Commit and push; get the pilot result reviewed before Step 3 | — |

If 2.3 says `both files are by [...]`, the two files carry the same annotator id: fix the
files (step 2.1/2.2 with the right id), never the command.

## Step 3 · A labels every post — about 1,540 posts, many sessions

| # | Who | Do | Output |
|---|---|---|---|
| 3.1 | A | Tool: sheet `data\annotations\sheet_a_blank.csv`, images `data\raw\PRISM`, id `A` | — |
| 3.2 | A | Sessions of 60–90 min; Export now and then as a backup | — |
| 3.3 | A | Final export | `data\annotations\a.csv` |
| 3.4 | — | `uv run python -m ppc.labels.annotate validate data/annotations/a.csv` | no problems listed (fix each one) |
| 3.5 | — | `uv run python scripts/run_pipeline.py --stages labels.quality_a` (also mid-way) | `results\p1\quality_a.json`: look at each warning; never change labels automatically |

## Step 4 · Drift retest (A, at the very end)

| # | Who | Do | Output |
|---|---|---|---|
| 4.1 | — | `uv run python scripts/run_pipeline.py --stages annotate.retest` | `data\annotations\retest_a_blank.csv` (A's first 20 posts) |
| 4.2 | A | Label it without opening `a.csv`; id `A` | `data\annotations\retest_a.csv` |
| 4.3 | — | `uv run python scripts/run_pipeline.py --stages labels.drift` | `results\p1\drift.json` (self-consistency, not the gate) |

## Step 5 · B labels the blind sample (≥ 200 posts)

| # | Who | Do | Output |
|---|---|---|---|
| 5.1 | — | `uv run python scripts/run_pipeline.py --stages annotate.sample` | `data\annotations\sheet_b_blank.csv` (pilot posts excluded) |
| 5.2 | B | Tool: that sheet, images `data\raw\PRISM`, id `B`; B never sees `a.csv` | `data\annotations\b.csv` |
| 5.3 | — | `uv run python scripts/run_pipeline.py --stages labels.quality_b` | `results\p1\quality_b.json` |

## Step 6 · Agreement — the gate

| # | Who | Do | Output |
|---|---|---|---|
| 6.1 | — | `uv run python scripts/run_pipeline.py --stages labels.agreement` | `results\p1\agreement.json`, `data\annotations\conflicts.csv`, `adjudication_blank.csv` |
| 6.2 | A | Every category needs **κ ≥ 0.60** (D-016); α, positive/negative agreement, PABAK and AC1 are reported next to it | — |
| 6.3 | A + B | Category below 0.60: sharpen its definition, re-annotate that category, keep the round-1 files | `results\p1\agreement_round2.json` |

## Step 7 · Adjudication and reference labels

| # | Who | Do | Output |
|---|---|---|---|
| 7.1 | A + B | Tool: sheet `data\annotations\adjudication_blank.csv`, id `adjudicated`; settle each conflict together | `data\annotations\adjudication.csv` |
| 7.2 | A + B | In `conflicts.csv`, column `reason` per row: `guide_gap`, `slip` or `ambiguous` (+ optional note) | coded `conflicts.csv` |
| 7.3 | — | `uv run python scripts/run_pipeline.py --stages labels.reasons labels.reference labels.validate` | `conflict_reasons.json`, `reference.csv`, `validation.json` with no errors |

## Step 8 · Publication-action labels (separate day, A and B)

| # | Who | Do | Output |
|---|---|---|---|
| 8.1 | A | In a spreadsheet, fill `data\annotations\actions\actions_a_blank.csv`: `annotator_id` (`A`), `action` (`no_warning` / `specific_warning` / `request_review`), `reason`, `annotation_timestamp`; without looking at the category labels | `data\annotations\actions\a.csv` |
| 8.2 | — | `uv run python scripts/run_pipeline.py --stages actions.sheet_b` | `actions_b_blank.csv` |
| 8.3 | B | Same as 8.1 with id `B` | `data\annotations\actions\b.csv` |
| 8.4 | — | `uv run python scripts/run_pipeline.py --stages actions.agreement`; settle `actions\conflicts.csv`; then `--stages actions.reference` | `action_agreement.json`, `actions\reference.csv` |

## Step 9 · Policy scenarios (100, synthetic)

| # | Who | Do | Output |
|---|---|---|---|
| 9.1 | A (author) | Fill the open columns of `data\scenarios\scenarios.csv` (see `data\scenarios\README.md`) | — |
| 9.2 | — | `uv run python scripts/run_pipeline.py --stages scenarios.review_sheet` | `data\scenarios\review.csv` |
| 9.3 | second person | Fill `review.csv` without the author's actions | merged back with `merge-review` |
| 9.4 | — | `uv run python scripts/run_pipeline.py --stages scenarios.check scenarios.build` | `scenarios_check.json`, `scenarios.parquet` |

## Step 10 · Final splits, data card, freeze

| # | Who | Do | Output |
|---|---|---|---|
| 10.1 | — | `uv run python scripts/run_pipeline.py --stages splits.finalize labels.datacard` (needs `finevip.images` done) | final manifests, `splits_report.json`, `data_card.md` |
| 10.2 | A | `splits_report.json`: each high-risk category needs ≥ 20 validation positives (D-020) | — |
| 10.3 | A | Commit and push everything | — |
| 10.4 | reviewer | Methodology and privacy reviews, then freeze `labels-v1` and `splits-v1` (`scripts/freeze.py`, Git tags) — only on the researcher's explicit go | `data\frozen\*.sha256`, tags |

The Datasets page of the web app (Research & Models → Datasets) shows these steps as a
progress strip; a step turns *done* only when its report is committed.

## When something goes wrong

| Message | Meaning | Fix |
|---|---|---|
| `No module named 'pandas'` / `'huggingface_hub'` | P1 tools not installed | `uv sync --extra data` |
| `both files are by ['…']` | the two files carry the same annotator id | relabel with ids `A` and `B`; never use `--retest` here |
| `needs the raw A and B files, not adjudicated/reference ones` | an adjudicated file was passed to agreement | use `a.csv` and `b.csv` |
| tool shows "no image folder" | step **2** of the tool was skipped | choose the folder itself (e.g. `data\raw\PRISM`), not one file |
| a plain coloured image | intended: some practice posts carry their information only in the caption | label from the caption |
