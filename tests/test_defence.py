"""Phase 8: the combined question bank and the defence slides config (D-079, D-080)."""

from __future__ import annotations

from pathlib import Path

from ppc.defence.bank import collect, main, parse, to_markdown
from ppc.thesis.core import Config, process

REPO = Path(__file__).resolve().parents[1]


def test_parse_handles_escapes_and_html():
    text = (
        "const Q=[\n"
        " ['Privacy','Why <code>no-store</code>?','Caches don\\'t keep it &amp; so on.',''],\n"
        " ['Data','Two?','Yes.','Trap: say \\'no\\'.']\n"
        "];"
    )
    qs = parse(text, 6)
    assert [q.question for q in qs] == ["Why `no-store`?", "Two?"]
    assert qs[0].answer == "Caches don't keep it & so on."
    assert qs[1].trap == "Trap: say 'no'." and qs[0].phase == 6


def test_every_phase_page_bank_is_collected():
    qs = collect(REPO)
    phases = {q.phase for q in qs}
    pages = {0} | {int(p.name[6:8]) for p in (REPO / "docs/phases/_src").glob("phase-0*.src.html")}
    assert phases == pages
    for phase in phases:  # CLAUDE.md: >= 20 questions per phase page
        assert sum(q.phase == phase for q in qs) >= 20, phase
    assert all(q.question and q.answer for q in qs)


def test_drill_sheet_can_hide_answers(tmp_path):
    qs = collect(REPO)[:3]
    assert "Model answer" in to_markdown(qs)
    assert "Model answer" not in to_markdown(qs, with_answers=False)
    out = tmp_path / "drill.md"
    assert main(["--root", str(REPO), "--phase", "4", "--shuffle", "1", "--out", str(out)]) == 0
    assert out.read_text().count("*Phase 4 ·") >= 20


def test_slides_are_under_the_numbers_rule():
    cfg = Config.load(REPO, "defence/slides.yaml")
    assert cfg.output == "slides.pptx"
    assert all(cfg.is_results_chapter(p.name) for p in cfg.chapter_files())
    report, _ = process(cfg)
    assert report.errors == []
