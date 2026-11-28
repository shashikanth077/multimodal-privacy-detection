---
name: weekly-note
description: Write the half-page weekly supervisor note (done, next, blocked, decisions, hours) from the git log, phase page progress and decisions log. Use at the end of each week or before a supervisor meeting.
---

# Weekly note

1. Determine the week number: weeks count from the `v0-setup` plan start (week 1 =
   2026-11-30 unless `docs/decisions.md` D-010 says otherwise). Ask the user for hours spent
   if not given.
2. Gather facts: `git log --since="7 days ago" --oneline`, tags created this week, the
   current phase page's task/gate lists, new or changed rows in `docs/decisions.md`, CI and
   deploy status.
3. Write `docs/weekly/week-NN.md` from `docs/weekly/TEMPLATE.md`:
   - **Done** — outcomes, not activity ("splits frozen, tag splits-v1"), with links.
   - **Next** — the next week's tasks from the phase page, max 5.
   - **Blocked / questions for supervisor** — concrete questions with options and a
     recommendation.
   - **Decisions taken** — D-ids.
   - Hours this week and cumulative vs plan (≈18/week); flag if > 10% behind and propose
     which item from the cut order to drop.
4. Keep it under half a page. Commit `docs: week NN note`.
