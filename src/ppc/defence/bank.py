"""Collect the defence question banks of every phase page into one drill sheet (Phase 8).

  python -m ppc.defence.bank                       # counts per phase and category
  python -m ppc.defence.bank --out defence/build/question-bank.md [--phase 4] [--shuffle 7]

Each phase page keeps its bank as ``const Q=[[category, question, answer, trap], ...]`` in
``docs/phases/_src/phase-0N-*.src.html`` (Phase 0: the hand-written page). The sheet is for
mock defences (the ``defence-examiner`` agent or a colleague asks, you answer aloud); it is
generated, so the pages stay the single source. See docs/phases/phase-08-defence.html.
"""

from __future__ import annotations

import argparse
import html
import random
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

STRING = r"'(?:\\.|[^'\\])*'"
ENTRY = re.compile(rf"\[\s*({STRING}(?:\s*,\s*{STRING})*)\s*\]")
BANK = re.compile(r"^const Q=\[(.*?)\n\];", re.S | re.M)  # line start: prose may name it


@dataclass(frozen=True)
class Question:
    phase: int
    category: str
    question: str
    answer: str
    trap: str


def _unquote(s: str) -> str:
    body = s[1:-1]
    body = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), body)
    return body


def _plain(s: str) -> str:
    s = re.sub(r"<code>(.*?)</code>", r"`\1`", s)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s).strip()


def page_sources(root: Path) -> dict[int, Path]:
    """Phase number → file that holds its bank (generated pages: the source)."""
    out: dict[int, Path] = {}
    p0 = root / "docs" / "phases" / "phase-00-setup.html"
    if p0.is_file():
        out[0] = p0
    for src in sorted((root / "docs" / "phases" / "_src").glob("phase-0*.src.html")):
        out[int(src.name[6:8])] = src
    return out


def parse(text: str, phase: int) -> list[Question]:
    m = BANK.search(text)
    if not m:
        return []
    qs = []
    for entry in ENTRY.finditer(m[1]):
        parts = [_plain(_unquote(s)) for s in re.findall(STRING, entry[1])]
        if len(parts) >= 3:
            parts += [""] * (4 - len(parts))
            qs.append(Question(phase, *parts[:4]))
    return qs


def collect(root: Path) -> list[Question]:
    qs: list[Question] = []
    for phase, path in page_sources(root).items():
        qs += parse(path.read_text(encoding="utf-8"), phase)
    return qs


def to_markdown(qs: Sequence[Question], with_answers: bool = True) -> str:
    lines = [
        "# Defence question bank",
        "",
        f"{len(qs)} questions, generated from the phase pages.",
        "",
    ]
    for n, q in enumerate(qs, 1):
        lines += [f"## {n}. {q.question}", "", f"*Phase {q.phase} · {q.category}*", ""]
        if with_answers:
            lines += [f"**Model answer.** {q.answer}", ""]
            if q.trap:
                lines += [f"**Trap.** {q.trap}", ""]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ppc.defence.bank")
    ap.add_argument("--root", default=".")
    ap.add_argument(
        "--out", help="write a Markdown drill sheet (e.g. defence/build/question-bank.md)"
    )
    ap.add_argument("--phase", type=int, action="append", help="only these phases (repeatable)")
    ap.add_argument(
        "--shuffle", type=int, metavar="SEED", help="shuffle with this seed (mock defence)"
    )
    ap.add_argument("--no-answers", action="store_true", help="questions only, for a live drill")
    a = ap.parse_args(argv)
    qs = collect(Path(a.root))
    if a.phase:
        qs = [q for q in qs if q.phase in a.phase]
    if a.shuffle is not None:
        random.Random(a.shuffle).shuffle(qs)
    per_phase = Counter(q.phase for q in qs)
    for phase in sorted(per_phase):
        print(f"phase {phase}: {per_phase[phase]} questions")
    print(f"total: {len(qs)}; categories: {len({q.category for q in qs})}")
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(to_markdown(qs, with_answers=not a.no_answers) + "\n", encoding="utf-8")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
