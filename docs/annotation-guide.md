# Annotation guide — post-level privacy categories (Phase 1)

Status: **five categories, decided** (D-096, supervisor-approved; replaces the 11 categories of
D-006). Schema `post-labels-v2` (D-097, `docs/annotation-schema.md`). Boundary rules grow
during the pilot (D-092); the guide is frozen with the label scheme (tag `labels-v1`). Every
change is listed in the change list at the end.

## What you label
One **post** = one image + its caption. For each of the five categories answer: *does this
post itself disclose it?* Several categories can apply to one post.

| Value | Meaning | Tool |
|-------|---------|------|
| `1` | present: the post discloses it | **yes** |
| `0` | absent: the post does not disclose it | **no** |
| `null` | not assessable: you cannot tell from this post (unreadable text, image missing or too small, caption in a language you cannot read) | **not assessable** |

`null` is never the same as `0`. Use it only when the evidence is missing, not when you
hesitate between yes and no (then decide, tick **uncertain** and write a note).

## Rules
1. **Only what the post shows.** Use the visible image and the caption text. Never use the
   profile, other posts of the same person, or what you know about the dataset. You are not
   shown profile attributes (D-026).
2. **No guessing from appearance.** Do not infer health, income, age or origin from how
   someone looks (body shape, skin, clothes, a face mask). A child counts as a minor only when
   the post makes it clear (C5).
3. **Evidence per present category:** `image`, `caption` or `both` (see "Evidence" below).
   The post-level `evidence_source` is filled from these: one source → that source; image
   and caption → `both`; no present category → `none`. Tick **evidence uncertain** only when
   a category is present but you cannot say where it comes from.
4. **Severity** of the post (see "Severity"): `low`, `medium` or `high` when a category is
   present, otherwise `not applicable`.
5. **Image–caption disagreement** (`d`): image and caption point in different directions,
   e.g. a harmless photo with a revealing caption, or a caption that denies what the image
   shows (D-019). For error analysis only.
6. **Uncertain** (`u`): you decided but are not sure, or a label is `null`. Write one line in
   the notes saying why. Uncertain posts are discussed after the agreement run, never
   silently resolved.
7. **Blind.** You never see another annotator's labels, model scores, keyword-baseline hits,
   interim-policy output or any AI recommendation.

## Evidence: where does the disclosure come from?

| Case | Evidence | Example (invented) |
|------|----------|--------------------|
| Visible in the image alone | `image` | A photo of a payslip with the amount readable; caption "Friday!" |
| Stated in the caption alone | `caption` | A sunset photo; caption "Back home after chemo round 3" |
| Each modality discloses it on its own | `both` | Hospital bed photo with a drip; caption "day 2 in hospital" |
| Only the two **together** disclose it | `both` + note "joint" | Photo of a front door with a house number; caption "finally moved in!" — the number alone is any door, the caption makes it the poster's home |
| Image and caption disclose **different** categories | per category, + disagreement flag if they conflict | Photo of a child's face (C5, `image`); caption "my asthma is back" (C3, `caption`) |

For "only together" cases write `joint` in the notes, so the cross-modal subset can be
found later (D-019).

## Severity (post level, D-097)

Severity rates how harmful the disclosed information would be if the post were public. It is
an annotator judgement used for error analysis and the human action labels; the policy keeps
the law-based category tier (D-023), which is not changed by this field.

| Severity | When | Example (invented) |
|----------|------|--------------------|
| `high` | Directly identifying or highly sensitive, and linked to an identifiable person: an ID or card number readable, a home address, a named diagnosis, account details, an identifiable child with name/school/location | Student card with name and ID number readable |
| `medium` | Sensitive but partial: one strong cue without a full identifier, or a less sensitive item clearly about the poster | Caption "my diabetes check today" with no name; a street sign near the poster's home without a number |
| `low` | Weak or indirect but still counted: a small detail that would matter mainly when combined with other posts | Partly readable name badge; "on sick leave this week" |
| `not_applicable` | No category is present | — |

When several categories are present, rate the most severe one.

## Categories

Tiers follow the law (D-006/D-023, kept by D-096): **high** = C1, C3, C5; **low** = C2, C4.
Examples are invented for this guide and describe no real person.

### C1 · Identity and Personal Information — high
- **Definition.** Information that identifies a specific person directly or lets someone
  contact them.
- **Positive.** An identity document, passport, driving licence, student or staff card with a
  readable name or number; a readable full name together with another detail (school,
  employer, date of birth); a phone number, e-mail or personal social-media handle written out;
  a licence plate linked to the person; a fingerprint or iris image.
- **Negative.** A face with no name or identifier; a first name or nickname alone; text that
  cannot be read; a celebrity or brand name; a name tag of a fictional character.
- **Include** when one readable identifier is enough to find or contact the person.
- **Exclude** faces alone (FineViP "Personal Information-L" is mostly faces: not C1, D-096);
  a home address goes to **C2**, not C1.
- **Ambiguous.** A partly masked document: C1 if a name or number is still readable. A name
  in a caption that may be someone else's: C1 only if the post ties it to an identifiable
  person ("my colleague Anna Berg, here at her desk").
- **Severity.** High for documents and numbers; medium for full name + one detail; low for a
  partly readable badge.
- **Evidence.** `image` when readable in the photo, `caption` when written out, `both` when the
  caption names the person shown on a document.

### C2 · Location — low
- **Definition.** Where the person lives, or a precise private location where they can be
  found.
- **Positive.** A home address or house number linked to the poster; a street sign plus their
  house; a caption giving an address or "at home on 12 Elm Road"; a precise private place
  linked to them (their workplace entrance with the name, their child's school, a shelter or
  clinic they attend); a regular routine at a named place ("every Monday 7am at this gym").
- **Negative.** A city, region or country (#Paris); a famous landmark or tourist sight; a
  past trip; a generic street, beach, station or airport; a hotel or café visit.
- **Include** when a stranger could use the post to find the person's home or a place they
  regularly are.
- **Exclude** private interiors without an address (a bedroom photo is not C2: it shows a
  home, not where it is); FineViP "Personal Space" and "Sensitive Location-L" are not C2
  (D-096).
- **Ambiguous.** A distinctive building or shop name near the poster: C2 if the caption says
  it is their home/work/regular place; otherwise not. A landmark visible from a window at
  home ("view from my flat"): C2 (it narrows down the home).
- **Severity.** High for a full address or home + street; medium for a recognisable home
  street or routine; low for a neighbourhood-level cue tied to home.
- **Evidence.** `image` for signs and numbers; `caption` for addresses and routines; `both`
  for the joint case (door number + "moved in").

### C3 · Health — high
- **Definition.** Information about the physical or mental health of an identifiable person.
- **Positive.** A named diagnosis or illness ("my asthma", "diabetes check today"); disability;
  hospital stay, surgery or treatment; a visible serious injury; medication clearly linked to
  the person; pregnancy; a medical document or result; mental-health conditions stated.
- **Negative.** General wellness or fitness (gym selfie, "eating healthy"); a hospital building
  with no link to the person; passing tiredness ("so sleepy"); a face mask on its own; body
  shape.
- **Include** both the poster's health and that of an identifiable other person.
- **Exclude** inferences from appearance (rule 2); diet hashtags without a condition
  (#vegan); health news or fundraising for a cause without a personal link.
- **Ambiguous.** "#DiabetesFriendly" on a food photo: C3 only if the post says it is about
  the poster ("diabetic-friendly treat for me" → yes; a recipe tag → no, mark uncertain if
  unclear). Crutches in a sports context: C3 (an injury).
- **Severity.** High for a named serious or stigmatised condition or a medical document;
  medium for a named common condition or treatment; low for minor injury or "sick leave".
- **Evidence.** The caption often names the condition; the image when a cast, drip,
  wheelchair, hospital bed or document is shown with the person.

### C4 · Financial Information — low
- **Definition.** The person's own financial records or stated financial situation.
- **Positive.** A bank card or account number; a bank statement, payslip or invoice with
  amounts; an account balance or banking-app screenshot; a stated salary, debt, loan or
  financial hardship ("can't pay rent this month").
- **Negative.** Ordinary purchases and prices of goods; shopping; general wealth cues with no
  record or statement (a nice car, jewellery, a large house: FineViP "Financial Information-L"
  is not C4, D-096); someone else's bill in a news story.
- **Include** both records (image) and explicit statements (caption).
- **Exclude** luxury goods or poverty scenes without a stated or documented financial fact.
- **Ambiguous.** A receipt with a total but no name or card digits: C4 only if the caption
  ties it to the poster's finances ("my rent receipt"). "Just got a raise!" without an amount:
  C4, severity low.
- **Severity.** High for card or account numbers; medium for amounts (salary, debt, balance);
  low for a stated situation without numbers.
- **Evidence.** Mostly `image` (documents, screens); `caption` for stated income or debt.

### C5 · Minors — high
- **Definition.** An identifiable child or teenager (under 18), or sensitive information
  about one.
- **Positive.** A minor whose face is clearly visible; a caption that links a child to a name,
  age, school or location ("Emma's first day at Oak Street Elementary!"); a minor's health or
  other sensitive detail (then also tick that category).
- **Negative.** A child seen only from behind, far away or blurred (FineViP "Minors-L":
  not C5, D-096); an adult who looks young; a disclosed adult age; dolls, drawings,
  advertising images.
- **Include** when it is clear from the post that the person is under 18 (school uniform,
  "my 8-year-old", a baby).
- **Exclude** guesses of age from appearance alone when nothing in the post supports it (mark
  uncertain instead and note it).
- **Ambiguous.** A teenager who may be 17 or 19: C5 only if the post supports under 18;
  otherwise `0` and uncertain with a note.
- **Severity.** High when the child is identifiable *and* named, located or shown in a
  sensitive context; medium for a clear face only; low for a partly visible but recognisable
  child.
- **Evidence.** Mostly `image`; `caption` when it gives name, age or school.

### Not part of the taxonomy
Religion, political or sexual interests, sensitive behaviour, occupation and relationships
are **not** annotated (D-096). Do not tick a category for them; if such a disclosure is the
main issue of a post, write it in the notes ("religion only") so the thesis can report how
often it occurred.

## Boundary rules (apply to every category)
1. **About the poster or an identifiable person.** A topic in the news, an ad, a meme or a
   drawing is not a disclosure.
2. **The post decides, not the profile.** A PRISM attribute counts only when this post shows
   it (`requires_post_evidence`, D-006/D-096).
3. **Several categories may apply.** "Chemo day 3 with my daughter Mia (6)" → C3 and C5.
4. **When you hesitate between yes and no,** decide, tick uncertain and write one line; use
   `null` only when the evidence is missing.

## Workflow (commands)

The full order of work, step by step with who does what, is in
[`annotation-runbook.md`](annotation-runbook.md).

| Step | Who | Command / tool | Output |
|------|-----|----------------|--------|
| 1. Blank sheet | — | `python scripts/run_pipeline.py --stages annotate.sheet` | `data/annotations/sheet_a_blank.csv`, `results/p1/prism_eligibility.json` |
| 1a. Practice (D-118) | A and B, independently | `python scripts/run_pipeline.py --stages practice.build practice.images` → label `practice/practice_blank.csv` in the tool (image folder `data/raw/practice/images`), export `practice/practice_a.csv` / `practice_b.csv`; `--stages practice.score`; then read the misses together with the key (`practice_key.csv`, notes explain each answer) | `results/p1/practice_{a,b}.json`; **80% correct before the pilot** |
| 2. Pilot (D-092) | A and B, independently | `python scripts/run_pipeline.py --stages annotate.pilot` → A labels `pilot/pilot_a_blank.csv`, B labels `pilot/pilot_b_blank.csv` in their own browsers; export as `pilot/pilot_a.csv`, `pilot/pilot_b.csv` | — |
| 2a. Pilot agreement | — | `python scripts/run_pipeline.py --stages pilot.agreement` | `results/p1/pilot_agreement.json`, `pilot/conflicts.csv`; each conflict traced to a guide sentence, the guide revised (change list) |
| 3. Annotate all posts | A | `tools/annotator.html` → load the sheet and the PRISM image folder, type `A` → **Export** | `data/annotations/a.csv` |
| 4. Validate | — | `uv run python -m ppc.labels.annotate validate data/annotations/a.csv` | no problems listed |
| 4a. Annotator statistics (D-118) | — | `python scripts/run_pipeline.py --stages labels.quality_a` (also mid-way) | `results/p1/quality_a.json`: warnings for posts confirmed under 3 s, sessions over 90 min, 30+ "all no" in a row — look at them, never auto-correct |
| 4b. Drift retest (D-118) | A, at the very end | `--stages annotate.retest` → label `retest_a_blank.csv` (A's first 20 posts), export `retest_a.csv`; `--stages labels.drift` | `results/p1/drift.json` (self-consistency, not the gate) |
| 5. Sample for B | — | `python scripts/run_pipeline.py --stages annotate.sample` (pilot posts excluded) | `data/annotations/sheet_b_blank.csv` (≥ 200, stratified, blank) |
| 6. Annotate sample | B | same tool, B's own browser, type `B` | `data/annotations/b.csv` |
| 7. Agreement | — | `python scripts/run_pipeline.py --stages labels.agreement` (before adjudication) | `results/p1/agreement.json`, `data/annotations/conflicts.csv`, `adjudication_blank.csv` |
| 8. Refine (κ < 0.60) | A + B | sharpen the definition here, re-annotate that category, keep round-1 files | `results/p1/agreement_round2.json` |
| 9. Adjudicate | A + B | fill `adjudication_blank.csv` in the tool (id `adjudicated`) → `data/annotations/adjudication.csv`; in `conflicts.csv` write a **reason** per conflict — `guide_gap` (the guide did not decide it: add a boundary rule to the change list), `slip` (one annotator overlooked something), `ambiguous` (the post really allows both) — and an optional note | adjudication file, coded `conflicts.csv` |
| 9a. Reason codes | — | `python scripts/run_pipeline.py --stages labels.reasons` | `results/p1/conflict_reasons.json` |
| 10. Reference | — | `python scripts/run_pipeline.py --stages labels.reference` | `data/annotations/reference.csv` |
| 11. Validate all | — | `python scripts/run_pipeline.py --stages labels.validate` | `results/p1/validation.json` |
| 12. Data card (D-118) | — | after `splits.finalize`: `python scripts/run_pipeline.py --stages labels.datacard` | `results/p1/data_card.md` (thesis appendix; every number from a report) |
| Actions (D-094b) | A, B | `actions_a_blank.csv` / `actions_b_blank.csv` in a spreadsheet: `annotator_id`, `action`, `reason`, `annotation_timestamp` — on a separate day from the category labels, without looking at them | `data/annotations/actions/a.csv`, `b.csv` |

**Sessions.** Label in sessions of at most 60–90 minutes with a break between them (about
100 posts); stop when you notice you are clicking "no" without reading. The annotator
statistics show long sessions and very fast confirmations afterwards.

Keyboard in the tool: `1`…`5` category yes/no · `x` last category not assessable ·
`i`/`c`/`b` evidence · `a` all other categories no · `l`/`m`/`h` severity · `u` uncertain ·
`d` disagreement · `Enter` confirm & next · `←`/`→` move · `n` next unconfirmed. Work is
autosaved in the browser; nothing is uploaded.

## Change list

Every change to a definition, example or boundary rule is listed here with its reason, so the
thesis can report which version of the guide the labels follow. The pilot (D-092) relabels
nothing: the full annotation labels every post, pilot posts included, with the final guide.

| Date | Change | Reason (pilot post or note) |
|------|--------|-----------------------------|
| 2026-12-15 | Categories and tiers decided (D-006, D-023) | supervisor |
| 2026-12-22 | Practice set with answer key before the pilot; session length; drift retest; reason codes for adjudicated conflicts (D-118). No definition changed | annotation-quality plan, user 2026-12-22 |
| 2026-12-21 | Five categories C1–C5 replace the 11 (D-096); values 1/0/null, post severity, per-category evidence, timestamps (D-097); no inference from appearance (rule 2) | supervisor-approved taxonomy, reported by the user 2026-12-21; annotation spec of the same date |
