---
name: defence-questions
description: Write or extend the defence question bank on a phase's HTML page — ≥20 project-specific questions with model answers and traps, in the page's Q array format. Use when creating a phase page, after any deviation from the plan, at phase completion, and when the user wants to practise for the defence.
---

# Defence questions for phase N

The bank lives in the `Q` array inside `docs/phases/phase-0N-*.html`:
`['Category','Question?','Model answer.','Trap (or empty string)']`. The page renders
filters, a random drill and self-rating from it — do not change that code.

## Source material (read first)
The phase page, the code and configs built in the phase, `docs/decisions.md`, results JSON
in `results/`, and `CLAUDE.md`. Use the `defence-examiner` agent in bank mode for a draft.

## Rules
- **≥20 questions per phase**, at least 5 categories. Typical categories: Motivation,
  Methodology, Data & ethics, Models, Statistics, Policy, Engineering, Reproducibility,
  Azure & privacy, Limitations.
- Every question is about **this** project (names a dataset, split, rule, metric, file,
  number or decision ID). No generic textbook questions.
- Model answers: 2–5 sentences, concrete, defend the choice with its reason and its
  alternative; cite numbers only from generated results (never invent them — if a number
  does not exist yet, say "reported in results/<file> after P5").
- Include ≥3 questions that make the student admit a limitation honestly, and ≥2 "what if"
  questions (what if the test set had been used for thresholds; what if FineViP links die).
- Each deviation from the plan gets its own question.
- Traps: name the tempting weak answer ("don't say 'best practice' — name the risk").
- Escape HTML-sensitive characters inside the JS strings (`'` → `\'`, avoid raw `<`).
- Keep existing questions; edit an answer only if it became wrong, and keep numbering stable
  (self-ratings are stored by index — append new questions at the end).

## Verify
Open the page with Playwright: no console errors, the drill button shows a question, the
filter count per category is > 0.
