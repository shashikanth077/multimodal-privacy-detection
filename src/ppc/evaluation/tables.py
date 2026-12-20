"""Thesis tables and figures generated from results/p5/<split>/evaluation.json (rule 5).

  python -m ppc.evaluation.tables --split test   # results/p5/tables/test/*.md|*.tex|*.svg

No number is typed by hand: every cell comes from the evaluation JSON, formatted as
"estimate [low, high]". Tables built from a validation rehearsal carry a banner saying so and
must never appear in the thesis results chapter. Figures need matplotlib (`research` extra);
without it they are skipped and listed as skipped.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

BANNER = "VALIDATION REHEARSAL — not a thesis result (split = val)"


def fmt(v: float | None, digits: int = 3) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def fmt_ci(d: dict | None, digits: int = 3) -> str:
    if not d or d.get("estimate", d.get("difference")) is None:
        return "n/a"
    est = d.get("estimate", d.get("difference"))
    flag = "†" if d.get("unstable") else ""
    if d.get("low") is None:
        return f"{est:.{digits}f}{flag}"
    return f"{est:.{digits}f} [{d['low']:.{digits}f}, {d['high']:.{digits}f}]{flag}"


def markdown(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def latex(header: Sequence[str], rows: Sequence[Sequence[str]], caption: str) -> str:
    def esc(s: str) -> str:
        return s.replace("&", r"\&").replace("%", r"\%").replace("_", r"\_")

    lines = [
        r"\begin{table}[t]",
        r"\centering",
        rf"\caption{{{esc(caption)}}}",
        r"\begin{tabular}{" + "l" * len(header) + "}",
        r"\toprule",
        " & ".join(esc(h) for h in header) + r" \\",
        r"\midrule",
    ]
    lines += [" & ".join(esc(c) for c in r) + r" \\" for r in rows]
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines) + "\n"


KEYS = ("precision", "recall", "f1", "accuracy", "false_positive_rate")


def mean_over_seeds(per_seed: dict, category: str, key: str) -> float | None:
    vals = [v[category][key] for v in per_seed.values()]
    return None if any(x is None for x in vals) else float(sum(vals) / len(vals))


def build_tables(ev: dict) -> dict[str, tuple[list[str], list[list[str]], str]]:
    tables: dict[str, tuple[list[str], list[list[str]], str]] = {}
    for src, b in ev["by_source"].items():
        tables[f"rq1_{src}"] = (
            ["Detector", "Macro-F1", "Macro-AP", "High-risk recall"],
            [
                [m, fmt_ci(r["macro_f1"]), fmt_ci(r["macro_ap"]), fmt_ci(r["high_risk_recall"])]
                for m, r in b["rq1"].items()
            ],
            f"RQ1 — detectors on {src} ({b['n_posts']} posts, {b['n_groups']} groups); "
            "95% cluster-bootstrap CI, mean over seeds",
        )
        tables[f"per_category_{src}"] = (
            ["Detector", "Category", "Precision", "Recall", "F1", "Accuracy", "FP rate"],
            [
                [m, c, *(fmt(mean_over_seeds(r["per_category_per_seed"], c, k)) for k in KEYS)]
                for m, r in b["rq1"].items()
                for c in ev["categories"]
            ]
            + [
                [f"{n} (baseline)", c, *(fmt(bl["per_category"][c][k]) for k in KEYS)]
                for n, bl in (b.get("baselines") or {}).items()
                for c in ev["categories"]
            ],
            f"Per-category results on {src} at each detector's validation thresholds, mean "
            "over seeds; accuracy is dominated by negatives, read it with P/R/F1",
        )
        for n, bl in (b.get("baselines") or {}).items():
            tables[f"baseline_{n}_{src}"] = (
                ["Baseline", "Macro-F1", "High-risk recall", "False-warning rate"],
                [
                    [
                        n,
                        fmt_ci(bl["macro_f1"]),
                        fmt_ci(bl["high_risk_recall"]),
                        fmt_ci(bl["false_warning_rate"]),
                    ]
                ],
                f"Baseline {n} on {src}: {bl['kind']}; {bl['ci_note']}",
            )
            tables[f"baseline_{n}_differences_{src}"] = (
                ["Comparison", "Difference [95% CI]", "p", "p (Holm)"],
                [
                    [k, fmt_ci(v), fmt(v["p_value"]), fmt(v["p_holm"])]
                    for k, v in bl["differences"].items()
                ],
                f"Paired differences model - {n} on {src} (own Holm family); {bl['ci_note']}",
            )
        tables[f"rq2_{src}"] = (
            ["Comparison", "Difference [95% CI]", "p", "p (Holm)"],
            [[k, fmt_ci(v), fmt(v["p_value"]), fmt(v["p_holm"])] for k, v in b["rq2"].items()],
            f"RQ2 — paired bootstrap differences on {src}",
        )
        if b.get("rq3"):
            r3 = b["rq3"]
            tables[f"rq3_{src}"] = (
                ["Setting", "Agreement", "Missed required", "Consistency across seeds"],
                [
                    [
                        label,
                        fmt_ci(r3[key]["agreement"]),
                        fmt_ci(r3[key]["missed_required_rate"]),
                        fmt(r3[key]["consistency_across_seeds"]),
                    ]
                    for key, label in (
                        ("policy_off", "Model only"),
                        ("policy_on", "Model + policy"),
                    )
                ]
                + [
                    [
                        "Difference (on - off)",
                        fmt_ci(r3["on_minus_off"]["agreement"]),
                        fmt_ci(r3["on_minus_off"]["missed_required_rate"]),
                        "",
                    ]
                ],
                f"RQ3 — policy layer on {src} scenarios ({r3['model']}, n = {r3['n']})",
            )
        r4 = b["rq4"]
        tables[f"rq4_{src}"] = (
            ["High-risk recall", "False-warning rate", "Review rate"],
            [
                [
                    fmt_ci(r4["high_risk_recall"]),
                    fmt_ci(r4["false_warning_rate"]),
                    fmt_ci(r4["review_rate"]),
                ]
            ],
            f"RQ4 — operating point of the frozen policy on {src} ({r4['model']})",
        )
        tables[f"calibration_{src}"] = (
            ["Detector", "Macro-ECE", "Categories without positives"],
            [
                [m, fmt(c["macro_ece"]), str(len(c["categories_without_positives"]))]
                for m, c in b["calibration"].items()
            ],
            f"Calibration on {src} (first seed, {ev['by_source'][src]['n_posts']} posts)",
        )
    return tables


def reliability_figure(ev: dict, src: str, path: Path) -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    fig, ax = plt.subplots(figsize=(4.2, 4.2))
    ax.plot([0, 1], [0, 1], color="0.6", linewidth=1, linestyle="--", label="perfect")
    for m, c in ev["by_source"][src]["calibration"].items():
        xs, ys = [], []
        for cat in c["per_category"].values():
            for b in cat["bins"]:
                if b["n"]:
                    xs.append(b["mean_score"])
                    ys.append(b["positive_rate"])
        ax.scatter(xs, ys, s=8, label=m, alpha=0.6)
    ax.set_xlabel("mean calibrated score (bin)")
    ax.set_ylabel("share of positives (bin)")
    ax.set_title(f"Reliability — {src}" + (" (rehearsal)" if ev["rehearsal"] else ""))
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return True


def build(results: Path, split: str, out: Path) -> dict:
    ev = json.loads((results / split / "evaluation.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    banner = f"> **{BANNER}**\n\n" if ev["rehearsal"] else ""
    written, skipped = [], []
    for name, (header, rows, caption) in build_tables(ev).items():
        (out / f"{name}.md").write_text(f"{banner}**{caption}**\n\n" + markdown(header, rows))
        cap = f"{BANNER}. {caption}" if ev["rehearsal"] else caption
        (out / f"{name}.tex").write_text(latex(header, rows, cap))
        written += [f"{name}.md", f"{name}.tex"]
    for src in ev["by_source"]:
        f = out / f"reliability_{src}.svg"
        (written if reliability_figure(ev, src, f) else skipped).append(f.name)
    manifest = {
        "source": str(results / split / "evaluation.json"),
        "git_sha": ev["provenance"]["git_sha"],
        "rehearsal": ev["rehearsal"],
        "written": written,
        "skipped_figures_no_matplotlib": skipped,
    }
    (out / "DONE").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default="results/p5")
    ap.add_argument("--split", default="test", choices=["val", "test"])
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else Path(a.results) / "tables" / a.split
    m = build(Path(a.results), a.split, out)
    print(f"{len(m['written'])} files → {out}" + (" (REHEARSAL)" if m["rehearsal"] else ""))


if __name__ == "__main__":
    main()
