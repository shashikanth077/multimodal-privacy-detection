"""CLI: python -m ppc.thesis check [--strict] | build | stats | refs [--config …] (P7, P8).

check     placeholders resolve or are listed as missing; no hand-typed numbers in the result
          chapters; every D-xxx exists. --strict also fails on missing values (draft-v1 gate).
build     check, then thesis/build/thesis.md and (with pandoc) thesis/build/thesis.docx.
stats     words per chapter against thesis/thesis.yaml word_targets, missing placeholders.
refs      reference list vs the VGTU minimums (>= 50 sources, all cited, >= 10 recent,
          >= 20 journal articles); --strict fails on any gap (D-094g).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from ppc.thesis.core import Config, Report, build, process


def _print(report: Report) -> None:
    for issue in report.errors:
        print(f"ERROR   {issue}")
    for issue in report.missing:
        print(f"MISSING {issue}")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ppc.thesis", description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["check", "build", "stats", "refs"])
    ap.add_argument("--root", default=".", help="repository root")
    ap.add_argument("--config", default="thesis/thesis.yaml", help="e.g. defence/slides.yaml")
    ap.add_argument("--strict", action="store_true", help="fail on values not available yet")
    a = ap.parse_args(argv)
    cfg = Config.load(Path(a.root).resolve(), a.config)

    if a.command == "refs":
        from ppc.thesis import refs

        res = refs.check(cfg.bibliography, cfg.chapter_files())
        print(
            f"sources {res['entries']} (cited {res['cited_in_text']}), recent {res['recent']}, "
            f"journal articles {res['journal_articles']}"
        )
        for g in res["gaps"]:
            print(f"GAP     {g}")
        for k in res["uncited_entries"]:
            print(f"UNCITED {k}")
        for k in res["citations_without_entry"]:
            print(f"NO ENTRY {k}")
        return 1 if a.strict and not res["ok"] else 0

    if a.command == "stats":
        report, _ = process(cfg)
        total = 0
        for name, words in report.words.items():
            target = cfg.word_targets.get(name)
            total += words
            print(f"{name:<36} {words:>6} words" + (f" / {target} target" if target else ""))
        print(f"{'total':<36} {total:>6} words / {sum(cfg.word_targets.values())} target")
        print(
            f"placeholders not available yet: {len(report.missing)}; errors: {len(report.errors)}"
        )
        return 0

    if a.command == "check":
        report, _ = process(cfg)
        _print(report)
        ok = report.ok(strict=a.strict)
        print(
            f"thesis check {'OK' if ok else 'FAILED'}: {len(report.errors)} errors, "
            f"{len(report.missing)} values not available yet"
        )
        return 0 if ok else 1

    report, out = build(cfg)
    _print(report)
    if out is None:
        print("thesis build refused: fix the errors above")
        return 1
    if out.suffix == ".md":
        print(f"wrote {out}; pandoc not found, so no {cfg.output} (install pandoc on the laptop)")
    else:
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
