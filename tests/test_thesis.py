"""Phase 7: thesis placeholders, the numbers rule (rule 5) and decision references (D-078)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ppc.thesis.__main__ import main
from ppc.thesis.core import NOT_AVAILABLE, Config, build, process, typed_numbers

REPO = Path(__file__).resolve().parents[1]


def make_repo(tmp: Path, chapters: dict[str, str], results_chapters=("05-results.md",)) -> Config:
    (tmp / "thesis" / "chapters").mkdir(parents=True)
    (tmp / "docs").mkdir()
    (tmp / "docs" / "decisions.md").write_text("| D-046 | x | y |\n| D-071 | x | y |\n")
    (tmp / "thesis" / "thesis.yaml").write_text(
        "title: T\nnumbers_from_results: [" + ", ".join(results_chapters) + "]\n"
    )
    for name, text in chapters.items():
        (tmp / "thesis" / "chapters" / name).write_text(text)
    res = tmp / "results" / "p5" / "test"
    res.mkdir(parents=True)
    (res / "evaluation.json").write_text(
        json.dumps({"by_source": {"prism": {"rq1": {"M4": {"macro_ap": {"estimate": 0.81234}}}}}})
    )
    (tmp / "results" / "p5" / "tables" / "test").mkdir(parents=True)
    (tmp / "results" / "p5" / "tables" / "test" / "rq1_prism.md").write_text(
        "| a |\n|---|\n| 1 |\n"
    )
    return Config.load(tmp)


NUM = "{{num:results/p5/test/evaluation.json#by_source.prism.rq1.M4.macro_ap.estimate:.3f}}"


def test_placeholders_resolve_from_results(tmp_path):
    cfg = make_repo(
        tmp_path,
        {
            "05-results.md": f"# Results\n\nAP was {NUM}.\n\n"
            "{{table:results/p5/tables/test/rq1_prism.md}}\n"
        },
    )
    report, out = process(cfg)
    assert report.errors == [] and report.missing == []
    assert "AP was 0.812." in out["05-results.md"]
    assert "| 1 |" in out["05-results.md"]


def test_missing_values_say_not_available_and_fail_only_strict(tmp_path):
    cfg = make_repo(
        tmp_path,
        {
            "05-results.md": "{{num:results/p5/test/evaluation.json#by_source.finevip.rq1:.3f}}\n"
            "{{table:results/p5/tables/test/rq9.md}}\n"
        },
    )
    report, out = process(cfg)
    assert NOT_AVAILABLE in out["05-results.md"]
    assert "Table not available yet" in out["05-results.md"]
    assert len(report.missing) == 2 and report.ok() and not report.ok(strict=True)


def test_hand_typed_numbers_fail_in_result_chapters_only(tmp_path):
    text = "M4 reached 0.81 AP and 12% fewer misses.\n"
    cfg = make_repo(tmp_path, {"05-results.md": text, "03-methodology.md": text})
    report, _ = process(cfg)
    files = {e.file for e in report.errors}
    assert files == {"thesis/chapters/05-results.md"}
    assert {e.message.split("'")[1] for e in report.errors} == {"0.81", "12%"}


@pytest.mark.parametrize(
    "line",
    [
        "See Table 5.2 and Fig. 3 in Section 4.1.",
        "## 5.1 RQ1",
        "Frozen as policy-v1.0 before labels-v1 was used.",
        "Run `--alpha 0.05` as shown.",
        "As reported earlier [@orekondy2017].",
        "A quoted figure 0.9 from an article. <!-- number-ok: quoted, not our result -->",
        f"Our AP was {NUM}.",
    ],
)
def test_allowed_numbers_are_not_flagged(line):
    assert typed_numbers(line) == []


def test_code_blocks_are_ignored():
    assert typed_numbers("```\nscore = 0.5\n```\nnothing typed\n") == []


def test_rehearsal_and_interim_sources_are_refused_in_results(tmp_path):
    cfg = make_repo(
        tmp_path,
        {
            "05-results.md": "{{num:results/p5/val/evaluation.json#x}}\n"
            "{{num:results/interim/metrics.json#x}}\n",
            "03-methodology.md": "{{num:results/p5/val/evaluation.json#x}}\n",
        },
    )
    report, _ = process(cfg)
    assert [e.file for e in report.errors] == ["thesis/chapters/05-results.md"] * 2


def test_sources_outside_results_are_refused(tmp_path):
    text = "{{num:policy/rules.yaml#x}} {{num:results/../x.json#y}}\n"
    cfg = make_repo(tmp_path, {"03-methodology.md": text}, results_chapters=())
    report, _ = process(cfg)
    assert len(report.errors) == 2


def test_unknown_decisions_and_comments(tmp_path):
    cfg = make_repo(
        tmp_path,
        {
            "03-methodology.md": "Cost ratio (D-046), three actions (D-071), typo D-999.\n"
            "<!-- {{num:results/p5/val/evaluation.json#x}} notes are not resolved -->\n"
        },
        results_chapters=(),
    )
    report, out = process(cfg)
    assert [e.message for e in report.errors] == ["D-999 is not in docs/decisions.md"]
    assert "{{num:results/p5/val" in out["03-methodology.md"]


def test_build_writes_markdown_and_refuses_on_errors(tmp_path):
    cfg = make_repo(tmp_path, {"05-results.md": f"# Results\n\n{NUM}\n"})
    report, out = build_without_pandoc(cfg)
    assert out is not None and out.name == "thesis.md"
    assert "0.812" in out.read_text()
    (cfg.chapters / "06-discussion.md").write_text("typed 0.5\n")
    cfg.numbers_from_results.append("06-discussion.md")
    report, out = build_without_pandoc(cfg)
    assert out is None and report.errors


def build_without_pandoc(cfg: Config):
    import ppc.thesis.core as core

    orig = core.shutil.which
    core.shutil.which = lambda _: None
    try:
        return build(cfg)
    finally:
        core.shutil.which = orig


def test_repository_thesis_passes_the_check(capsys):
    """CI gate: the real chapters never contain hand-typed result numbers or unknown D-ids."""
    assert main(["check", "--root", str(REPO)]) == 0
    assert "thesis check OK" in capsys.readouterr().out
