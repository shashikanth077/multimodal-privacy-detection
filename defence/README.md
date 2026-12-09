# Defence (Phase 8)

```bash
uv run python -m ppc.defence.bank --out defence/build/question-bank.md      # all phase question banks
uv run python -m ppc.defence.bank --shuffle 7 --no-answers --out defence/build/drill.md
uv run python -m ppc.thesis check --config defence/slides.yaml               # numbers rule on slides
uv run python -m ppc.thesis build --config defence/slides.yaml               # defence/build/slides.pptx (pandoc)
cd web && npm run demo:record                                                 # demo video → defence/build/video/
```

- `slides/` — slide outline, one file per part; numbers only via placeholders (D-078).
- `demo-script.md` — the live demo, step by step, with the fallback for each step.
- Local, never committed: `reference.pptx` (VGTU slide template) and `build/`.
