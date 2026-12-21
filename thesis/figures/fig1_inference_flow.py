"""Fig. 1 of the thesis: inference flow of the framework for one post (Introduction, 1.8.3).

  uv run python thesis/figures/fig1_inference_flow.py          # writes fig1-inference-flow.svg
  cd web && node ../thesis/figures/render_svg.cjs ../thesis/figures/fig1-inference-flow.svg \\
      ../thesis/figures/fig1-inference-flow.png               # PNG for Word (Playwright)

Grayscale, serif, no numbers (rule 5 does not apply). Keep it in step with the method: M1-M4,
frozen encoders chosen by the pilot (D-030), M3 after calibration (D-093), the written policy
frozen after validation (rule 1), the policy-off path for RQ3, no evidence regions or spans.
A test checks that the committed SVG is current.
"""

from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).with_name("fig1-inference-flow.svg")
W, H = 2100, 1180
IN, CORE = "#eeeeee", "#d9d9d9"  # input boxes, model/policy boxes
X = "\u00d7"  # multiplication sign in the decision-table label


class Canvas:
    def __init__(self) -> None:
        self.out: list[str] = []

    def box(self, x, y, w, h, lines, fill="#ffffff", sw=3, size=30, bold_first=False) -> None:
        self.out.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{fill}" '
            f'stroke="#222" stroke-width="{sw}"/>'
        )
        lh = size * 1.22
        y0 = y + h / 2 - (len(lines) - 1) * lh / 2 + size * 0.35
        for i, t in enumerate(lines):
            weight = "bold" if bold_first and i == 0 else "normal"
            self.out.append(
                f'<text x="{x + w / 2}" y="{y0 + i * lh:.1f}" font-size="{size}" '
                f'font-weight="{weight}" text-anchor="middle">{t}</text>'
            )

    def arrow(self, x1, y1, x2, y2, dash=False, both=False) -> None:
        d = ' stroke-dasharray="10 8"' if dash else ""
        s = ' marker-start="url(#a0)"' if both else ""
        self.out.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#222" '
            f'stroke-width="3"{d}{s} marker-end="url(#a)"/>'
        )

    def path(self, d, dash=False) -> None:
        dd = ' stroke-dasharray="10 8"' if dash else ""
        self.out.append(
            f'<path d="{d}" fill="none" stroke="#222" stroke-width="3"{dd} marker-end="url(#a)"/>'
        )

    def label(self, x, y, lines, size=24, anchor="start", italic=True) -> None:
        st = ' font-style="italic"' if italic else ""
        for i, t in enumerate(lines):
            self.out.append(
                f'<text x="{x}" y="{y + i * size * 1.2:.1f}" font-size="{size}" '
                f'text-anchor="{anchor}"{st}>{t}</text>'
            )


def build() -> str:
    c = Canvas()
    # inputs and frozen encoders
    c.box(30, 200, 200, 120, ["Post image"], IN, size=32)
    c.box(30, 720, 200, 120, ["Caption text"], IN, size=32)
    enc = dict(size=28, bold_first=True)
    c.box(
        290,
        185,
        310,
        150,
        ["Image encoder (frozen)", "CLIP ViT-B/32 or SigLIP,", "chosen by a pilot"],
        **enc,
    )
    c.box(
        290,
        705,
        310,
        150,
        ["Text encoder (frozen)", "DeBERTa-v3 or SBERT,", "chosen by a pilot"],
        **enc,
    )
    c.arrow(230, 260, 290, 260)
    c.arrow(230, 780, 290, 780)
    # heads
    c.box(670, 105, 280, 110, ["M1", "image-only head"], **enc)
    c.box(
        670,
        460,
        280,
        140,
        ["M4 early fusion", "joint head on both", "representations"],
        CORE,
        **enc,
    )
    c.box(670, 845, 280, 110, ["M2", "caption-only head"], **enc)
    c.arrow(600, 225, 670, 165)
    c.arrow(600, 300, 670, 495)
    c.arrow(600, 740, 670, 565)
    c.arrow(600, 815, 670, 900)
    # calibration
    c.box(
        1020,
        330,
        290,
        400,
        [
            "Calibration",
            "per model and",
            "category, fitted",
            "on the validation",
            "set (temperature",
            "or isotonic)",
        ],
        **enc,
    )
    c.arrow(950, 160, 1020, 390)
    c.arrow(950, 530, 1020, 530)
    c.arrow(950, 900, 1020, 670)
    # late fusion after calibration
    c.box(
        1380,
        590,
        250,
        140,
        ["M3 late fusion", "weighted calibrated", "M1 + M2 scores"],
        CORE,
        **enc,
    )
    c.arrow(1310, 660, 1380, 660)
    # written policy, policy layer, action
    c.box(
        1700,
        70,
        360,
        190,
        [
            "Written policy (YAML)",
            "category tiers from GDPR",
            "and severity taxonomies;",
            "thresholds tuned on",
            "validation, then frozen",
        ],
        IN,
        size=26,
        bold_first=True,
    )
    c.box(
        1700,
        330,
        360,
        300,
        [
            "Policy layer",
            "decision table:",
            f"category tier {X}",
            f"calibrated score {X}",
            "evidence (image / caption",
            f"/ both) {X} modality",
            "agreement",
        ],
        CORE,
        sw=5,
        **enc,
    )
    c.arrow(1880, 260, 1880, 330)
    c.arrow(1310, 380, 1700, 380)
    c.label(1330, 362, ["calibrated scores of M1, M2 or M4"], size=22)
    c.arrow(1310, 470, 1700, 470)
    c.label(1330, 452, ["M1 + M2: evidence and agreement"], size=22)
    c.arrow(1630, 620, 1700, 590)
    c.label(1600, 580, ["M3"], size=22)
    c.box(
        1700,
        770,
        360,
        140,
        ["Action", "no warning / specific", "warning / request review"],
        IN,
        **enc,
    )
    c.arrow(1880, 630, 1880, 770)
    c.label(1895, 715, ["policy on"], size=22)
    # policy-off bypass (RQ3)
    c.path("M 1165 730 L 1165 870 L 1700 870", dash=True)
    c.label(1185, 905, ["policy off (RQ3 comparison): one threshold per category"], size=22)
    # independent reference
    c.box(
        1700,
        1000,
        360,
        140,
        ["Independent reference", "actions (annotators, blind", "to models and rules)"],
        size=26,
        bold_first=True,
    )
    c.arrow(1880, 910, 1880, 1000, dash=True, both=True)
    c.label(1895, 962, ["evaluation (RQ3)"], size=22)
    c.label(
        30,
        1080,
        [
            "Inference flow for one post. Encoders are frozen; heads, calibration, fusion weights "
            "and thresholds",
            "are fitted on training and validation data only, and the test split is used once "
            "after the freeze.",
        ],
        size=24,
    )
    marker = (
        '<marker id="{id}" viewBox="0 0 10 10" refX="{rx}" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto"><path d="{d}" fill="#222"/></marker>'
    )
    defs = marker.format(id="a", rx=9, d="M0,0 L10,5 L0,10 z") + marker.format(
        id="a0", rx=1, d="M10,0 L0,5 L10,10 z"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="Liberation Serif, Times New Roman, serif" '
        f'fill="#111">\n<defs>{defs}</defs>\n<rect width="100%" height="100%" fill="#fff"/>\n'
        + "\n".join(c.out)
        + "\n</svg>\n"
    )


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(OUT)
