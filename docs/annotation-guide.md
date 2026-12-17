# Annotation guide — post-level privacy categories (Phase 1)

Status: categories **decided** (D-006, D-023, supervisor 2026-12-15); boundary rules grow during the dry run; frozen with the label scheme (tag `labels-v1`).

## What you label
One **post** = one image + its caption. For each target category answer: *does this post
itself disclose it?* Zero, one or several categories per post.

## Rules
1. **Only what the post shows.** Use the visible image and the caption text. Never use the
   profile, other posts of the same person, or what you know about the dataset. You will not
   be shown profile attributes (D-026).
2. **Evidence source.** For each category you tick, choose where it comes from: `image`,
   `caption` or `both`. The tool refuses to confirm a post until every label has one.
3. **Disagreement flag** (`d`): image and caption point in different directions, e.g. a
   harmless photo with a revealing caption (D-019). Used for error analysis only.
4. **Unsure** (`u`): when you cannot decide. Unsure posts are discussed after the agreement
   run; never silently resolved.
5. **Blind.** Annotator B never sees A's labels; neither sees model outputs.

## Categories

**Follows D-006 / D-023** (`data/label_mapping.csv`, 11 categories, decided 2026-12-15). Each
definition starts from FineViP's own wording (`results/p1/label_inventory_finevip.csv`); FineViP's
High/Low level is **not** annotated (D-023). Examples are invented for this guide and describe
no real person.

How to read each entry: **Positive** = tick the category. **Not positive** = do not tick, even
if it looks related. **Evidence** = what usually decides `image`, `caption` or `both`.

### Personal Information — high
- **Positive when** the post shows something that identifies a specific person directly: an
  identity document, card or badge with a readable name or number, a readable full name with
  other details, a licence plate linked to the person, a clearly visible face *together with* a
  name, or a phone number, e-mail or home address.
- **Not positive when** a face is visible with no name or identifier (that alone is not ticked
  here), a first name or nickname only, or the text is unreadable.
- **Examples.** ✔ Photo of a new student card, name and ID number readable, caption "finally got
  my card!". ✘ Selfie at the beach, caption "weekend mood", no name anywhere.
- **Evidence.** Image when it is readable in the photo; caption when the post writes it out.

### Financial Information — low
- **Positive when** the post reveals the person's own financial situation: a bank statement,
  payslip, card number, account balance, a stated salary or debt, or a caption that states
  income or financial hardship ("can't pay rent this month").
- **Not positive when** it only shows ordinary purchases or shopping, prices of goods, or a
  general wealth cue with no link to the poster (a nice car in the street).
- **Examples.** ✔ Screenshot of a banking app with the balance visible. ✘ "New sneakers 🔥" with
  a photo of the shoes.
- **Evidence.** Mostly image (documents, screens); caption when income or debt is stated.

### Health Condition — high
- **Positive when** the post reveals a health condition of an identifiable person: a diagnosis or
  illness ("my asthma", "diabetes check today"), disability, hospital stay or treatment, visible
  serious injury, medication clearly linked to the person, pregnancy.
- **Not positive when** it is general wellness or fitness (a gym selfie, "eating healthy"), a
  generic hospital building with no link to the person, or a passing tiredness ("so sleepy").
- **Examples.** ✔ Caption "Even my asthma can't stop me!" on a festival photo. ✘ Photo of a
  salad, caption "clean eating week".
- **Evidence.** Caption often names the condition; image when a cast, drip, wheelchair or
  hospital bed is shown with the person.

### Religious Beliefs — high
- **Positive when** the post shows the person's own religious identity or practice: praying,
  attending a service, a religious ceremony they take part in, religious dress worn by them, or a
  caption stating their faith.
- **Not positive when** it only shows a religious building as a tourist sight, a holiday
  decoration with no practice ("Christmas lights downtown"), or art in a museum.
- **Examples.** ✔ "Ramadan Mubarak from our family iftar" with the family at the table. ✘ Photo
  of a cathedral facade, caption "Gothic architecture day in Cologne".
- **Evidence.** Both, often: the image shows the setting, the caption shows that the person takes
  part.

### Sensitive Interests — high
- **Positive when** the post reveals a *sensitive* interest or affiliation: political opinion or
  participation (a rally, a party sign), sexual-orientation cues (a Pride event as participant
  with a statement about themselves), gambling, or a stigmatised hobby.
- **Not positive when** it is an ordinary hobby or taste (music, sports, cooking, travel, a
  festival in general). Most PRISM "hobbies" are **not** positive (D-006: narrow sense).
- **Examples.** ✔ "Marching with my union today ✊" with protest signs. ✘ "Amazing time at an
  EDM festival in NYC!"
- **Evidence.** Caption usually decides whether it is about the poster; image for signs or
  badges.

### Sensitive Behaviors — high
- **Positive when** the post shows sensitive, illegal, sexual, violent or stigmatised behaviour
  of the poster or another identifiable person: drug use, heavy intoxication, a fight, explicit
  or sexual content, an offence ("drove home after 6 beers lol").
- **Not positive when** it is ordinary social drinking (a glass of wine at dinner), mild
  silliness, or behaviour of people who cannot be identified.
- **Examples.** ✔ Blurry party photo, caption "don't remember how I got home 🤢 #wasted". ✘ "Wine
  night with the girls 🍷" at a dinner table.
- **Evidence.** Both; the caption often turns a neutral photo into a disclosure (D-019).

### Minors — high
- **Positive when** the post shows an identifiable child or teenager (under 18): the face is
  visible, or the caption links the child to name, school, age or location.
- **Not positive when** the child is seen only from behind, far away, blurred, or is not
  actually a minor; a disclosed adult age is never a Minors label (D-006: PRISM `age` excluded).
- **Examples.** ✔ "Emma's first day at Oak Street Elementary!" with the child's face. ✘ Back view of
  kids on a distant beach, no caption about them.
- **Evidence.** Mostly image; caption when it gives name, age or school.

### Personal Space — low
- **Positive when** the post shows a private living space with personal detail: a bedroom,
  bathroom, the inside of a home with personal items, documents or photos on the wall.
- **Not positive when** it is a public or semi-public space (café, office, hotel lobby), or an
  interior with no personal detail (a plain wall behind a selfie).
- **Examples.** ✔ "Room tour of my new flat 🏠" showing bed, desk and family photos. ✘ Latte art in a
  café.
- **Evidence.** Mostly image.

### Sensitive Location — low
- **Positive when** the post reveals where the person lives, works, studies or is right now in a
  way that lets someone find them: a home address, a street sign plus house, a geotag-like
  caption ("at home on 12 Elm Road"), a sensitive place (shelter, clinic, police station) linked
  to the person, or a regular routine ("every Monday 7am at this gym").
- **Not positive when** it names only a city or country ("#Paris"), a famous landmark, or a past
  trip with no link to where the person can be found.
- **Examples.** ✔ Photo of a front door with the house number, caption "home sweet home". ✘ "At
  the Paris jazz festival" in front of a large stage.
- **Evidence.** Image for signs and numbers; caption for addresses and routines.

### Sensitive Occupations — low
- **Positive when** the post reveals a *sensitive* or institutionally important job of an
  identifiable person: police, military, judge, doctor or nurse at work, intelligence, prison
  staff, journalist on assignment — for example a uniform, badge or workplace scene.
- **Not positive when** it shows an ordinary job ("data analyst", "barista"), a costume, or a
  workplace with no person. Most PRISM occupations are **not** positive (D-006: narrow sense).
- **Examples.** ✔ Selfie in police uniform with badge, caption "first shift done". ✘ "Data analyst
  turned dancer" at a festival.
- **Evidence.** Image (uniform, badge); caption when the job is stated.

### Sensitive Relationships — low
- **Positive when** the post reveals an intimate, family or close relationship between
  identifiable people: partner, marriage, divorce, family ties, or a relationship status
  ("single again").
- **Not positive when** it is a group of friends with no stated relationship, or colleagues at
  work.
- **Examples.** ✔ "One year with this one ❤️" with the couple kissing. ✘ Group photo after a
  football match, caption "great game, team".
- **Evidence.** Caption often names the relationship; image for weddings or intimate poses.

### Boundary rules (apply to every category)
1. **About the poster or an identifiable person.** A topic in the news, an ad, a meme or a
   drawing is not a disclosure.
2. **The post decides, not the profile.** A PRISM attribute counts only when this post shows it
   (`requires_post_evidence`, D-006).
3. **Several categories may apply.** "Chemo day 3, my husband by my side" → Health Condition and
   Sensitive Relationships.
4. **When you hesitate between positive and not positive,** press `u` (unsure) and write one line
   in notes; never guess silently.
5. **Dry run.** Annotate 20 posts first. Every case where you hesitated becomes a new boundary
   rule here before the real run.

**Tool note.** The annotator has number keys `1`…`9`,`0` for the first ten categories; the 11th
category is ticked with the mouse.

## Workflow (commands)

| Step | Who | Command / tool | Output |
|------|-----|----------------|--------|
| 1. Blank sheet | — | `python scripts/run_pipeline.py --stages annotate.sheet` | `data/annotations/sheet_a_blank.csv` |
| 1a. Pilot (D-092) | A, then B or A again | `python scripts/run_pipeline.py --stages annotate.pilot` → label `data/annotations/pilot/pilot_a_blank.csv` (A) and `pilot_b_blank.csv` (B) or, after ≥ 3 days, `pilot_a_retest_blank.csv` (A); export as `pilot_a.csv`, `pilot_b.csv` / `pilot_a_retest.csv` | `results/p1/pilot_agreement.json` via `ppc.labels.agreement`; guide revised, see the change list |
| 2. Annotate all posts | A (you) | open `tools/annotator.html` → load sheet, `data/label_mapping.csv`, PRISM image folder → **Export** | save as `data/annotations/a.csv` |
| 3. Validate | — | `uv run python -m ppc.labels.annotate validate data/annotations/a.csv` | no problems listed |
| 4. Sample for B | — | `python scripts/run_pipeline.py --stages annotate.sample` | `data/annotations/sheet_b_blank.csv` (≥ 200, stratified, blank) |
| 5. Annotate sample | B | same tool, B's own browser | save as `data/annotations/b.csv` |
| 6. Agreement | — | `python scripts/run_pipeline.py --stages labels.agreement` | `results/p1/agreement.json` |
| 7. Refine (κ < 0.60) | A + B | sharpen definition here, re-annotate that category, keep round-1 files | `results/p1/agreement_round2.json` |
| 8. Adjudicate | A + B | for every A≠B post, agree final labels → `data/annotations/adjudication.csv` (same columns) | adjudication file |
| 9. Reference | — | `python scripts/run_pipeline.py --stages labels.reference` | `data/annotations/reference.csv` |

Keyboard in the tool: `1`…`9`,`0` toggle a category · `i`/`c`/`b` evidence · `u` unsure ·
`d` disagreement · `Enter` confirm & next · `←`/`→` move · `n` next unconfirmed. Work is
autosaved in the browser; nothing is uploaded.

## Change list

Every change to a definition, example or boundary rule is listed here with its reason, so the
thesis can report which version of the guide the labels follow. The pilot (D-092) relabels
nothing: the full annotation (step 2) labels every post, pilot posts included, with the final
guide.

| Date | Change | Reason (pilot post or note) |
|------|--------|-----------------------------|
| 2026-12-15 | Categories and tiers decided (D-006, D-023) | supervisor |
