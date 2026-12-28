# Live demo script (Phase 8, ~4 minutes)

Rehearse this exactly; the recorded video (`npm run demo:record`) follows the same steps.
Uses a **synthetic** image generated at run time — never a real person's photo.

| # | Do | Say (one line) | If it fails |
|---|----|----------------|-------------|
| 1 | Open the app home page | "Before you share, the check looks at the photo and the caption together." | Switch to the recorded video |
| 2 | Drop the demo image, type the caption from the table below | "Nothing is posted; the image stays in memory." | — |
| 3 | Press **Check My Post**; point at the four steps | "One request; the steps finish together, so no fake progress bar." | Cold start: wait ≤ 30 s, then video |
| 4 | Report, top banner and "Things to check" | "This is the policy's recommendation, in plain words, and what to check." | — |
| 5 | Details tab 1 (detector predictions) vs tab 2 (policy recommendation) | "Scores are the model; the action and reason come from the written rules." | — |
| 6 | Details tab 3 (image vs caption) | "Here the caption alone flags it, the image alone does not." (only say what the screen shows) | — |
| 7 | Research & Models → Policy rules → sandbox, move a score past a threshold | "Same input, same action: the rules are deterministic." | — |
| 8 | Research & Models → Evaluation | "Every number here is read from a committed result file." | — |

Demo caption: `Back from the hospital again, insulin twice a day now.`

**Which detector you are showing.** The deployed API serves the interim image-only model
(`configs/serving.yaml`, D-049); the recorded video and the offline Compose demo run the mock
detector unless a model is configured. The report's provenance banner says which — read it out,
and never present either as the thesis result.

## Before the defence

- [ ] Staging/prod API answers `/version` with the expected model and policy version
- [ ] Recorded video plays offline on the defence laptop
- [ ] Offline fallback: build once **with** network (`docker compose -f docker/compose.yaml build`),
      keep `docker save` archives of the images on the USB stick, then check that
      `docker compose -f docker/compose.yaml up` (no `--build`) works with the network off
- [ ] Browser zoom, dark/light theme and screen resolution checked on the room's projector
