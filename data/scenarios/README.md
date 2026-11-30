# Scenario set (RQ3)

Short **synthetic** posts written by the author, each with the action the written policy
should return. Used only to measure the policy layer in Phase 4/5 (agreement with expected
actions) — **never** to choose thresholds (that would make RQ3 circular).

Columns of `scenarios_template.csv` (copy to `scenarios.csv`):

| Column | Meaning |
|--------|---------|
| `id` | `S001`, `S002`, … |
| `caption` | the post text |
| `image_description` | what the image shows (or a path to a synthetic image) |
| `expected_categories` | target categories, `;`-separated (`''` = none) |
| `expected_action` | `no_warning` · `specific_warning` · `request_review` |
| `reason` | one line: why this action (cite the rule idea, not a threshold) |
| `author` / `checked_by` | who wrote it / who checked it (second person, ≥ 10 checked) |

Coverage target for the first 40 (week 7): every category × every action at least once,
plus caption–image disagreement cases (harmless photo + revealing caption, and the reverse).
