# UI/UX audit — Privacy Post-Check (2026-12-09)

Scope: the web app on branch `feature/ui-revamp` (React 19 + MUI, D-064..D-070) and the API it
calls, compared with the thesis (aim, RQ1–RQ4, §1.5 "Policy-Constrained and Rule-Based
Decisions") and the redesign brief "pre-publication privacy assistant". The deployed staging site
(`master`) still runs the earlier React 18 app with the interim image model (D-049); this branch is
not deployed yet.

## 1. What exists and works (keep)

| Area | What works today | Where |
|---|---|---|
| Upload | Drag-and-drop + file picker, local preview (object URL), type/size checks that mirror the API (JPEG/PNG/WebP, ≤ 5 MB), caption ≤ 2,200 chars | `web/src/components/forms/ImageDropzone.tsx`, `web/src/utils/validation.ts` |
| Composer | `/compose`: post card preview, check on "Post", per-action consequence, simulated posting | `web/src/features/compose/*` |
| Results | Decision banner (icon + word), reasons with rule ids, 6-step "how the decision was made", every category with score vs threshold, image regions and caption highlights **only from the API** | `web/src/features/results/*`, `web/src/components/tables/CategoryTable.tsx` |
| Policy | Read-only rules table from `GET /policy`, sandbox via `POST /policy/simulate` (real engine) | `web/src/features/policy/*` |
| Research | Served model card (val AP, ECE before/after, thresholds, recall) from the bundle; Phase 5 tables when `results/p5/*/evaluation.json` exists, else "not available yet"; datasets from `results/p1/*_load.json` | `web/src/features/{evaluation,datasets}/*`, `src/ppc/api/reports.py` |
| History | Opt-in, metadata only (D-065), search/filter/pagination, delete one / all, 30-day purge | `web/src/features/history/*`, `src/ppc/api/history.py` |
| API | `/analyze` (mock or interim model), `/policy`, `/policy/simulate`, `/results`, `/datasets`, `/history`, `/version`; no-store; access log without bodies | `src/ppc/api/*` |
| Quality | 31 Vitest tests, 1 Playwright E2E (real API), contract test against `openapi.json`, no CSP errors, 390 px without horizontal scroll | `web/src/**/*.test.ts*`, `web/e2e/` |

## 2. Conflicts with the thesis (must fix)

1. **Five actions instead of three.** The thesis (§1.5, Table 2, CLAUDE.md) defines exactly three
   actions: *no warning*, *specific warning*, *request for review*. The branch added `mask_redact` and
   `block` (D-066, still "proposal"). The brief says: do not silently replace the thesis actions.
   → Decided "keep five, show three" (D-071): the schema and engine keep five, every policy file and
   the UI use only the three thesis actions (test-enforced). The masking preview is replaced by a
   *highlight* of the flagged words/region in the report.
2. **No modality comparison for the user.** RQ1/RQ2 compare image-only, caption-only and combined,
   but the results page shows one detector's answer. → Add an "image only / caption only / combined"
   comparison (section 4).
3. **Prediction and recommendation are mixed.** The category table shows score, threshold and
   action in one row; the brief and the thesis ("keeps the evidence separate from the advice",
   Orekondy et al., 2017) want them visibly separate. → Two blocks: *What the model detected* and
   *What the policy recommends*.

## 3. UX problems

| # | Problem | Effect |
|---|---|---|
| U1 | Nine sidebar items in a dark navy "dashboard" shell; Dashboard is the home page with KPI cards and a chart | Feels like an admin/security console, not a tool a user opens before posting |
| U2 | Two ways to check a post (Create Post, Privacy Analysis) with different wording | Users don't know which one to use |
| U3 | Technical terms on user pages: "M2", "variant", "policy on/off", "baseline", "rule M03", "evidence: both" | Jargon in the main journey |
| U4 | No processing feedback beyond a spinner text | Users can't tell what is being checked |
| U5 | Retention information spread over three places, one of them in Settings | Privacy promise not visible at the point of upload |
| U6 | "Detection Results" is empty unless you just ran a check; it's a separate page in the nav | Dead-end page |
| U7 | Policy sandbox, datasets and evaluation sit next to user pages | Research tools mixed into the user journey |
| U8 | Settings page mostly holds research defaults (detector, policy on/off, demo mode) | Users don't need it; researchers need it in the research area |

## 4. Missing functionality

| Brief item | Status | Plan |
|---|---|---|
| Home = composer with "Before you share, check what you reveal." | missing | New home page (`/`) |
| Processing steps (image, caption, combine, policy) | missing | Steps shown while the single request runs; marked done only when the answer arrives; no percentages (the API has no progress events) |
| Image-only vs caption-only vs combined | missing | One request returns the three views (D-072); views the server can't produce say why (e.g. interim model: image only until `labels-v1`) |
| Disagreement between image and caption | missing | Shown per category when both single-modality scores exist and differ by ≥ the policy's `disagreement_at_least` (read from the policy file) — never invented |
| Prediction vs recommendation separated | partial | Split report into "Detected" and "Recommendation" blocks |
| My Checks | exists as "Analysis History" | Rename, simplify, keep delete |
| How It Works | missing | Static explainer page: modalities, policy, limitations, data handling |
| Research & Models | split over Evaluation, Datasets, Policy, Privacy Analysis | One area with tabs: Models, Evaluation, Datasets, Policy rules + sandbox, Research check (M1–M4, policy on/off) |
| Precision/recall per category | partial | From P5 `per_category_per_seed` when available; model card has recall at threshold |
| Model version comparison | partial | Table of the served model + P5 models when committed; otherwise "not available yet" |

## 5. Proposed information architecture

```
User area (light, top navigation)          Research & Models (separate, tabbed)
  /            Check a post (composer)       /research            Models (served model card)
  /report      Privacy report (last check)   /research/evaluation Phase 5 (val / test)
  /checks      My Checks (opt-in history)    /research/datasets   FineViP, PRISM
  /how         How It Works                  /research/policy     Rules + sandbox
                                             /research/check      Research check (M1–M4, policy on/off)
```

Design: light neutral background, white cards, navy text, blue primary actions, soft
green/amber/red with icon + word, a top bar with three user links and a quieter "Research" link;
no sidebar in the user area; mobile = bottom-safe single column.

## 6. Files to change

| File(s) | Change |
|---|---|
| `src/ppc/policy/schema.py`, `engine.py`, `policy/rules.mock.yaml`, `policy/golden/mock.yaml`, `policy/schema.json`, `tests/test_policy.py` | Policy files restricted to the three thesis actions (D-071) |
| `src/ppc/api/schemas.py`, `main.py`, `mock.py`, `service.py` (+ tests) | Optional modality comparison in `/analyze` (D-072) |
| `web/src/app/router.tsx`, `components/layout/*` | New shell: user top bar + research area |
| `web/src/features/compose/*` → `features/check/*` | Home composer, processing steps, report |
| `web/src/features/report/*` (new) | Overall status, detected vs recommended, evidence, modality comparison, disagreement |
| `web/src/features/how/*` (new) | How It Works |
| `web/src/features/history/*` → My Checks | Simplified wording |
| `web/src/features/{evaluation,datasets,policy,analysis}/*` → `features/research/*` | Moved under Research & Models with tabs |
| `web/src/features/dashboard/*`, `settings/*` | Removed (settings folded into Research; privacy text into How It Works / composer) |
| `web/src/utils/actions.tsx`, `types/api.ts`, `contract.test.ts`, `e2e/check-post.spec.ts` | Three actions; new routes |
| `docs/decisions.md`, `CLAUDE.md`, `README.md` | D-066 withdrawn; new IA decision; modality-comparison decision |

## 7. Honesty rules kept

- No number, region, span or disagreement that the API did not return.
- Unavailable views say why ("needs the thesis labels, labels-v1") instead of being hidden or faked.
- No progress percentages; steps reflect the one request that actually runs.
- "Not stored" is said only for uploads (true by design); history says exactly what is kept and
  that the user can delete it (implemented); no "GDPR-compliant" claim.
