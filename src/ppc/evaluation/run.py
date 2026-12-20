"""Phase 5 evaluation: one run over calibrated scores of M1-M4 x seeds → results/p5/<split>/.

  python -m ppc.evaluation.run --config configs/eval/p5.yaml --split val   # rehearsal
  python -m ppc.evaluation.run --config configs/eval/p5.yaml --split test  # once, after freeze

What it computes (thesis RQs; phase page docs/phases/phase-05-evaluation.html):
- RQ1  per detector: macro-F1, macro-AP, high-risk recall with cluster-bootstrap 95% CIs,
       per-category P/R/F1/AP; F1 at each detector's own validation thresholds (D-056).
- RQ2  paired bootstrap differences (late vs early fusion, fusion vs single modality),
       Holm-adjusted over the comparison family (D-054); exact McNemar per comparison and
       category on seed-consensus correctness as a secondary test, own Holm family (D-094).
- RQ3  policy on vs off on the rows with a human reference action (`expected_action`, D-094b:
       independent annotators, never derived from the policy): agreement, missed required and
       unnecessary warnings, consistency across seeds, exact McNemar on correct actions.
- RQ4  operating point of the frozen policy: post-level high-risk recall, false-warning rate,
       review rate.
- baselines (D-095): rule-based detectors such as the caption keyword list KW, in their own
       block and table, never an M row: per-category P/R/F1/accuracy/false-positive rate,
       macro-F1, high-risk recall, post-level false-warning rate, paired differences
       M - baseline (own Holm family), and ids of false matches for the error analysis.
- calibration (ECE, Brier, reliability bins) and an error list (ids only, no content).
Every block is reported per `source` (e.g. prism, finevip, scenario): synthetic and real
data are never pooled (CLAUDE.md rule 7).

Safety (CLAUDE.md rule 1): the split guard runs *before* any score file is opened; a test
run also needs a policy with status `frozen`, and a second test run is refused unless a
reason is given, which is then recorded in the output (D-057).

Score files: <scores_dir>/<split>/<model>_seed<k>.parquet with columns `id`, `group`,
`split`, optional `source`, `expected_action`, `disagreement`, and per category `y_<cat>`,
`p_<cat>` (calibrated), optional `pi_<cat>`/`pt_<cat>` (image/caption scores) and
`ev_<cat>` (evidence). All files must hold the same ids (rule 2: same posts for M1-M4).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ppc import guard, runtime
from ppc.evaluation import bootstrap, calibration, policy_metrics
from ppc.evaluation.metrics import average_precision, per_category
from ppc.policy.engine import CategoryScore, decide
from ppc.policy.schema import Policy

REPO = Path(__file__).resolve().parents[3]
DEFAULT_EVIDENCE = {"M1": "image", "M2": "caption", "M3": "both", "M4": "both"}


class EvaluationRefused(RuntimeError):
    """A precondition of the single, frozen evaluation run is not met."""


@dataclass
class Scores:
    ids: np.ndarray
    groups: np.ndarray
    source: np.ndarray
    y: np.ndarray  # (n, k) 0/1
    p: np.ndarray  # (n, k) calibrated scores
    frame: pd.DataFrame  # aligned to ids; extra columns (evidence, expected_action, ...)


# ----------------------------------------------------------------------------- loading
def load_scores(path: Path, split: str, categories: Sequence[str]) -> Scores:
    guard.assert_split_allowed(split)  # before the file is read (rule 1)
    df = pd.read_parquet(path)
    found = set(df["split"].unique())
    if found != {split}:
        raise EvaluationRefused(f"{path.name}: expected only split {split!r}, found {found}")
    missing = [f"{x}_{c}" for c in categories for x in ("y", "p") if f"{x}_{c}" not in df]
    if missing:
        raise EvaluationRefused(f"{path.name}: missing columns {missing}")
    df = df.sort_values("id", kind="stable").reset_index(drop=True)
    if df["id"].duplicated().any():
        raise EvaluationRefused(f"{path.name}: duplicate ids")
    source = df["source"].astype(str).to_numpy() if "source" in df else np.full(len(df), "all")
    return Scores(
        ids=df["id"].astype(str).to_numpy(),
        groups=df["group"].astype(str).to_numpy(),
        source=source,
        y=df[[f"y_{c}" for c in categories]].to_numpy().astype(int),
        p=df[[f"p_{c}" for c in categories]].to_numpy().astype(float),
        frame=df,
    )


def load_all(cfg: dict, split: str, categories: Sequence[str]) -> dict[str, dict[int, Scores]]:
    root = Path(cfg["scores_dir"]) / split
    out: dict[str, dict[int, Scores]] = {}
    ref: Scores | None = None
    for m in cfg["models"]:
        out[m] = {}
        for s in cfg["seeds"]:
            sc = load_scores(root / f"{m}_seed{s}.parquet", split, categories)
            if ref is None:
                ref = sc
            elif not (np.array_equal(sc.ids, ref.ids) and np.array_equal(sc.y, ref.y)):
                raise EvaluationRefused(
                    f"{m} seed {s}: posts or labels differ from {cfg['models'][0]} "
                    "(rule 2: same posts for M1-M4)"
                )
            out[m][s] = sc
    return out


def baseline_files(cfg: dict, split: str, name: str) -> tuple[Path, Path]:
    root = Path(cfg["scores_dir"]) / split
    return root / f"{name}_seed0.parquet", root / f"{name}_PROVENANCE.json"


def frozen_sha(sha_file: Path, path: str) -> str | None:
    """The hash recorded for `path` in a freeze record (sha256sum format, scripts/freeze.py)."""
    if not sha_file.exists():
        return None
    for line in sha_file.read_text().splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) == 2 and parts[1].lstrip("*").strip() == path:
            return parts[0]
    return None


def check_baselines(cfg: dict, split: str) -> dict[str, dict]:
    """Before any score file is read: every baseline has a valid threshold, its score file
    and its provenance; on test, the definition it was made from (e.g. the keyword list)
    must be the one hashed in the freeze record (rule 1, D-095)."""
    prov = {}
    for name, spec in (cfg.get("baselines") or {}).items():
        thr = float(spec["threshold"])
        if not 0 < thr <= 1:
            raise EvaluationRefused(f"baseline {name}: threshold {thr} must be in (0, 1]")
        scores, pfile = baseline_files(cfg, split, name)
        for f in (scores, pfile):
            if not f.exists():
                raise EvaluationRefused(
                    f"baseline {name}: {f} is missing (pipeline stage baseline.keyword"
                    + (".test" if split == "test" else "")
                    + ")"
                )
        doc = json.loads(pfile.read_text())
        if split == "test":
            sha_file = REPO / spec["frozen_in"] if spec.get("frozen_in") else None
            want = frozen_sha(sha_file, spec["definition"]) if sha_file else None
            if want is None:
                raise EvaluationRefused(
                    f"baseline {name}: {spec.get('definition')} is not in the freeze record "
                    f"{spec.get('frozen_in')}; freeze it with policy-v1.0 first"
                )
            if doc.get("keywords_sha256") != want:
                raise EvaluationRefused(
                    f"baseline {name}: its score file was made from a list that differs from "
                    "the frozen one; rescore with the frozen list"
                )
        prov[name] = doc
    return prov


def load_baselines(
    cfg: dict, split: str, categories: Sequence[str], ref: Scores
) -> dict[str, Scores]:
    """Baseline score files (<name>_seed0.parquet): deterministic rules, one file is enough.
    They must hold the same posts, labels, groups and sources as M1-M4 (rule 2)."""
    out = {}
    for name in cfg.get("baselines") or {}:
        sc = load_scores(baseline_files(cfg, split, name)[0], split, categories)
        same = all(
            np.array_equal(a, b)
            for a, b in (
                (sc.ids, ref.ids),
                (sc.y, ref.y),
                (sc.groups, ref.groups),
                (sc.source, ref.source),
            )
        )
        if not same:
            raise EvaluationRefused(
                f"baseline {name}: posts, labels, groups or sources differ from "
                f"{cfg['models'][0]} (rule 2); write it with --like <M1 score file>"
            )
        out[name] = sc
    return out


def model_thresholds(path: Path, categories: Sequence[str]) -> np.ndarray:
    doc = json.loads(path.read_text())
    if doc.get("provenance") is None:
        raise EvaluationRefused(f"{path}: thresholds without provenance")
    return np.array([doc["categories"][c]["chosen"]["threshold"] for c in categories])


# ----------------------------------------------------------------------------- metrics
def _f1s(y: np.ndarray, pred: np.ndarray) -> list[float]:
    out = []
    for j in range(y.shape[1]):
        t, p = y[:, j].astype(bool), pred[:, j]
        if t.sum() == 0:
            continue
        tp = (t & p).sum()
        out.append(0.0 if tp == 0 else 2 * tp / (2 * tp + (~t & p).sum() + (t & ~p).sum()))
    return out


def macro_f1(y: np.ndarray, pred: np.ndarray) -> float | None:
    f = _f1s(y, pred)
    return float(np.mean(f)) if f else None


def macro_ap(y: np.ndarray, p: np.ndarray) -> float | None:
    aps = [a for j in range(y.shape[1]) if (a := average_precision(y[:, j], p[:, j])) is not None]
    return float(np.mean(aps)) if aps else None


def high_recall(y: np.ndarray, pred: np.ndarray, high: np.ndarray) -> float | None:
    t = y[:, high].astype(bool)
    return None if t.sum() == 0 else float((t & pred[:, high]).sum() / t.sum())


def seed_mean(fn, seeds: dict[int, tuple]) -> bootstrap.Metric:
    """Metric over a resample = mean over seeds (seed noise and sampling noise together)."""

    def metric(idx: np.ndarray) -> float | None:
        vals = [fn(*(a[idx] for a in arrays)) for arrays in seeds.values()]
        return None if any(v is None for v in vals) else float(np.mean(vals))

    return metric


# ----------------------------------------------------------------------------- policy
def decisions(
    policy: Policy, sc: Scores, model: str, categories: Sequence[str], rows: np.ndarray, on: bool
) -> list:
    df = sc.frame
    out = []
    for i in rows:
        cs = []
        for j, c in enumerate(categories):
            ev = df.at[i, f"ev_{c}"] if f"ev_{c}" in df else DEFAULT_EVIDENCE[model]
            pi = float(df.at[i, f"pi_{c}"]) if f"pi_{c}" in df else None
            pt = float(df.at[i, f"pt_{c}"]) if f"pt_{c}" in df else None
            cs.append(
                CategoryScore(
                    category=c, score=float(sc.p[i, j]), evidence=ev, score_image=pi, score_text=pt
                )
            )
        out.append(decide(policy, cs, policy_on=on))
    return out


# ----------------------------------------------------------------------------- blocks
def rq1(
    data: dict[str, dict[int, Scores]],
    thr: dict[str, np.ndarray],
    rows: np.ndarray,
    high: np.ndarray,
    categories: Sequence[str],
    boot: dict,
) -> tuple[dict, dict]:
    groups = next(iter(next(iter(data.values())).values())).groups[rows]
    res, metric_fns = {}, {}
    for m, seeds in data.items():
        arrays = {s: (sc.y[rows], sc.p[rows] >= thr[m], sc.p[rows]) for s, sc in seeds.items()}
        f1 = seed_mean(lambda y, pr, p: macro_f1(y, pr), arrays)
        ap = seed_mean(lambda y, pr, p: macro_ap(y, p), arrays)
        hr = seed_mean(lambda y, pr, p: high_recall(y, pr, high), arrays)
        metric_fns[m] = {"macro_f1": f1, "high_risk_recall": hr}
        per_seed = {}
        for s, sc in seeds.items():  # P/R/F1 at the model's own thresholds, AP threshold-free
            pc = per_category(sc.y[rows], sc.p[rows] >= thr[m], categories)
            for j, c in enumerate(categories):
                pc[c]["ap"] = average_precision(sc.y[rows][:, j], sc.p[rows][:, j])
            per_seed[s] = pc
        res[m] = {
            "macro_f1": bootstrap.ci(f1, groups, **boot),
            "macro_ap": bootstrap.ci(ap, groups, **boot),
            "high_risk_recall": bootstrap.ci(hr, groups, **boot),
            "macro_f1_per_seed": {
                str(s): macro_f1(sc.y[rows], sc.p[rows] >= thr[m]) for s, sc in seeds.items()
            },
            "thresholds": dict(zip(categories, map(float, thr[m]), strict=True)),
            "per_category_per_seed": {str(s): v for s, v in per_seed.items()},
        }
    return res, metric_fns


def baseline_block(
    name: str,
    sc: Scores,
    spec: dict,
    rows: np.ndarray,
    high: np.ndarray,
    categories: Sequence[str],
    model_fns: dict,
    boot: dict,
) -> dict:
    """One rule-based baseline on the same rows as M1-M4 (D-095). Kept apart from RQ1."""
    thr = float(spec["threshold"])
    y, p = sc.y[rows], sc.p[rows]
    pred = p >= thr
    groups = sc.groups[rows]
    arrays = {0: (y, pred, p)}
    f1 = seed_mean(lambda y, pr, p: macro_f1(y, pr), arrays)
    hr = seed_mean(lambda y, pr, p: high_recall(y, pr, high), arrays)

    def false_warning(idx: np.ndarray) -> float | None:
        clean = ~y[idx].any(axis=1)
        return float(pred[idx][clean].any(axis=1).mean()) if clean.any() else None

    pc = per_category(y, pred, categories)
    diffs = {}
    for m in spec.get("compare_to") or []:
        if m not in model_fns:
            continue
        for metric, fn in (("macro_f1", f1), ("high_risk_recall", hr)):
            diffs[f"{m} - {name} · {metric}"] = bootstrap.paired(
                fn, model_fns[m][metric], groups, **boot
            )
    adj = bootstrap.holm({k: v["p_value"] for k, v in diffs.items()})
    for k in diffs:
        diffs[k]["p_holm"] = adj[k]
    ids = sc.ids[rows]
    return {
        "kind": "rule-based baseline, not a trained model (D-095)",
        "ci_note": "CIs over posts (cluster bootstrap) only: one deterministic run, no seed "
        "spread; in differences the model side is the mean over its seeds",
        "threshold": thr,
        "macro_f1": bootstrap.ci(f1, groups, **boot),
        "high_risk_recall": bootstrap.ci(hr, groups, **boot),
        "false_warning_rate": bootstrap.ci(false_warning, groups, **boot),
        "per_category": pc,
        "differences": diffs,
        "false_matches": {  # ids only: the qualitative look at ambiguous matches
            c: ids[~y[:, j].astype(bool) & pred[:, j]].tolist() for j, c in enumerate(categories)
        },
    }


def rq2(metric_fns: dict, comparisons: Sequence[Sequence[str]], groups, boot: dict) -> dict:
    res = {}
    for a, b in comparisons:
        for name in ("macro_f1", "high_risk_recall"):
            res[f"{b} - {a} · {name}"] = bootstrap.paired(
                metric_fns[a][name], metric_fns[b][name], groups, **boot
            )
    adj = bootstrap.holm({k: v["p_value"] for k, v in res.items()})
    for k in res:
        res[k]["p_holm"] = adj[k]
    return res


def consensus_correct(hits: Sequence[np.ndarray]) -> np.ndarray:
    """Per item: correct for the majority of seeds (ties count as wrong)."""
    return np.mean(np.stack(hits), axis=0) > 0.5


def rq2_mcnemar(
    data: dict[str, dict[int, Scores]],
    thr: dict[str, np.ndarray],
    rows: np.ndarray,
    categories: Sequence[str],
    comparisons: Sequence[Sequence[str]],
) -> dict:
    """Exact McNemar per comparison and category on seed-consensus correctness (D-094e),
    Holm-adjusted over the whole family. Secondary to the paired cluster bootstrap."""
    correct = {
        m: [(sc.p[rows] >= thr[m]) == (sc.y[rows] == 1) for sc in seeds.values()]
        for m, seeds in data.items()
    }
    res = {}
    for a, b in comparisons:
        for j, c in enumerate(categories):
            ca = consensus_correct([h[:, j] for h in correct[a]])
            cb = consensus_correct([h[:, j] for h in correct[b]])
            res[f"{b} vs {a} · {c}"] = bootstrap.mcnemar(ca, cb)
    adj = bootstrap.holm({k: v["p_value"] for k, v in res.items()})
    for k in res:
        res[k]["p_holm"] = adj[k]
    return res


def rq3(
    policy: Policy,
    seeds: dict[int, Scores],
    model: str,
    categories: Sequence[str],
    rows: np.ndarray,
    boot: dict,
) -> dict | None:
    first = next(iter(seeds.values()))
    if "expected_action" not in first.frame:
        return None
    labelled = first.frame["expected_action"].notna().to_numpy()
    rows = rows[labelled[rows]]  # only posts with a human reference action (D-094b)
    if len(rows) == 0:
        return None
    expected = first.frame["expected_action"].to_numpy()[rows]
    acts = {
        on: {
            s: np.array([d.action for d in decisions(policy, sc, model, categories, rows, on)])
            for s, sc in seeds.items()
        }
        for on in (True, False)
    }
    groups = first.groups[rows]

    def agree(on: bool):
        return lambda idx: float(
            np.mean([np.mean(a[idx] == expected[idx]) for a in acts[on].values()])
        )

    def missed(on: bool):
        def f(idx: np.ndarray) -> float | None:
            req = expected[idx] != "no_warning"
            if not req.any():
                return None
            return float(np.mean([np.mean(a[idx][req] == "no_warning") for a in acts[on].values()]))

        return f

    out = {"model": model, "n": len(rows)}
    for on, label in ((False, "policy_off"), (True, "policy_on")):
        out[label] = {
            "per_seed": {
                str(s): policy_metrics.agreement(list(expected), list(a))
                for s, a in acts[on].items()
            },
            "agreement": bootstrap.ci(agree(on), groups, **boot),
            "missed_required_rate": bootstrap.ci(missed(on), groups, **boot),
            "consistency_across_seeds": (
                policy_metrics.consistency({s: list(a) for s, a in acts[on].items()})
                if len(acts[on]) > 1
                else None
            ),
        }
    if "action_basis" in first.frame:
        # D-094b: rows decided by two people (agreed / adjudicated) vs one annotator, so the
        # reader can see whether RQ3 holds on the double-annotated subset alone
        basis = first.frame["action_basis"].to_numpy()[rows]
        out["by_basis"] = {}
        for name, mask in (
            ("double_annotated", basis != "single_annotator"),
            ("single_annotator", basis == "single_annotator"),
        ):
            if mask.any():
                out["by_basis"][name] = {
                    "n": int(mask.sum()),
                    **{
                        label: float(
                            np.mean([np.mean(a[mask] == expected[mask]) for a in acts[on].values()])
                        )
                        for on, label in (
                            (False, "policy_off_agreement"),
                            (True, "policy_on_agreement"),
                        )
                    },
                }
    out["on_minus_off"] = {
        "agreement": bootstrap.paired(agree(False), agree(True), groups, **boot),
        "missed_required_rate": bootstrap.paired(missed(False), missed(True), groups, **boot),
        "mcnemar_correct_action": bootstrap.mcnemar(
            consensus_correct([a == expected for a in acts[False].values()]),
            consensus_correct([a == expected for a in acts[True].values()]),
        ),
    }
    return out


def rq4(
    policy: Policy,
    seeds: dict[int, Scores],
    model: str,
    categories: Sequence[str],
    rows: np.ndarray,
    high: np.ndarray,
    boot: dict,
) -> dict:
    first = next(iter(seeds.values()))
    y = first.y[rows]
    risky = y[:, high].any(axis=1)
    clean = ~y.any(axis=1)
    acts = {
        s: np.array([d.action for d in decisions(policy, sc, model, categories, rows, True)])
        for s, sc in seeds.items()
    }

    def rate(mask: np.ndarray, hit):
        def f(idx: np.ndarray) -> float | None:
            m = mask[idx]
            if not m.any():
                return None
            return float(np.mean([np.mean(hit(a[idx][m])) for a in acts.values()]))

        return f

    warned = lambda a: a != "no_warning"  # noqa: E731
    groups = first.groups[rows]
    return {
        "model": model,
        "n": len(rows),
        "posts_with_high_risk": int(risky.sum()),
        "posts_without_risk": int(clean.sum()),
        "high_risk_recall": bootstrap.ci(rate(risky, warned), groups, **boot),
        "false_warning_rate": bootstrap.ci(rate(clean, warned), groups, **boot),
        "review_rate": bootstrap.ci(
            rate(np.ones(len(rows), bool), lambda a: a == "request_review"), groups, **boot
        ),
    }


def error_list(sc: Scores, thr: np.ndarray, categories: Sequence[str], rows: np.ndarray) -> dict:
    """Ids of missed and false detections per category (for the qualitative error analysis)."""
    pred = sc.p[rows] >= thr
    y = sc.y[rows].astype(bool)
    ids = sc.ids[rows]
    out: dict = {"per_category": {}}
    for j, c in enumerate(categories):
        out["per_category"][c] = {
            "missed": ids[y[:, j] & ~pred[:, j]].tolist(),
            "false": ids[~y[:, j] & pred[:, j]].tolist(),
        }
    if "disagreement" in sc.frame:  # D-019 subset: error analysis only
        d = sc.frame["disagreement"].to_numpy()[rows].astype(bool)
        out["disagreement_subset"] = {
            "n": int(d.sum()),
            "macro_f1": macro_f1(sc.y[rows][d], pred[d]) if d.any() else None,
            "macro_f1_rest": macro_f1(sc.y[rows][~d], pred[~d]) if (~d).any() else None,
        }
    return out


# ----------------------------------------------------------------------------- run
def preflight(cfg: dict, split: str, out_dir: Path, rerun_reason: str | None) -> Policy:
    guard.assert_split_allowed(split)
    policy = Policy.load(cfg["policy"])
    if split == "test":
        if policy.status != "frozen":
            raise EvaluationRefused(
                f"test evaluation needs a frozen policy; {cfg['policy']} has status "
                f"{policy.status!r} (CLAUDE.md rule 1)"
            )
        if (out_dir / "DONE").exists() and not rerun_reason:
            raise EvaluationRefused(
                "the test split was already evaluated; a rerun needs --rerun-reason, which is "
                "recorded in the results and must be logged in docs/decisions.md (D-057)"
            )
    cfg["_baseline_provenance"] = check_baselines(cfg, split)
    return policy


def evaluate(cfg: dict, split: str, rerun_reason: str | None = None) -> dict:
    out_dir = Path(cfg["out"]) / split
    policy = preflight(cfg, split, out_dir, rerun_reason)
    categories = list(policy.categories)
    high = np.array([policy.categories[c] == "high" for c in categories])
    data = load_all(cfg, split, categories)
    base = load_baselines(cfg, split, categories, data[cfg["models"][0]][cfg["seeds"][0]])
    thr = {
        m: model_thresholds(Path(cfg["thresholds_dir"]) / f"{m}.json", categories)
        for m in cfg["models"]
    }
    boot = {k: cfg["bootstrap"][k] for k in ("n_boot", "seed", "alpha")}
    pm = cfg["policy_model"]
    first = data[cfg["models"][0]][cfg["seeds"][0]]
    res: dict = {
        "split": split,
        "rehearsal": split != "test",
        "rerun_reason": rerun_reason,
        "provenance": runtime.provenance(),
        "policy": {"file": cfg["policy"], "version": policy.version, "status": policy.status},
        "policy_model": pm,
        "models": cfg["models"],
        "baselines": {b: cfg["_baseline_provenance"][b] for b in base},
        "seeds": cfg["seeds"],
        "categories": {c: policy.categories[c] for c in categories},
        "bootstrap": {**boot, "unit": "group (person / image / scenario)"},
        "by_source": {},
    }
    for src in sorted(set(first.source)):
        rows = np.flatnonzero(first.source == src)
        r1, fns = rq1(data, thr, rows, high, categories, boot)
        block = {
            "n_posts": len(rows),
            "n_groups": len(set(first.groups[rows])),
            "rq1": r1,
            "rq2": rq2(fns, cfg["comparisons"], first.groups[rows], boot),
            "rq2_mcnemar": rq2_mcnemar(data, thr, rows, categories, cfg["comparisons"]),
            "baselines": {
                b: baseline_block(b, sc, cfg["baselines"][b], rows, high, categories, fns, boot)
                for b, sc in base.items()
            },
            "rq3": rq3(policy, data[pm], pm, categories, rows, boot),
            "rq4": rq4(policy, data[pm], pm, categories, rows, high, boot),
            "calibration": {
                m: calibration.report(
                    seeds[cfg["seeds"][0]].y[rows],
                    seeds[cfg["seeds"][0]].p[rows],
                    categories,
                    cfg["ece_bins"],
                )
                for m, seeds in data.items()
            },
            "errors": error_list(data[pm][cfg["seeds"][0]], thr[pm], categories, rows),
        }
        res["by_source"][src] = block
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evaluation.json").write_text(json.dumps(res, indent=2, default=float) + "\n")
    (out_dir / "DONE").write_text(f"{res['provenance']['git_sha']}\n")
    return res


def load_config(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default="configs/eval/p5.yaml")
    ap.add_argument("--split", choices=["val", "test"])
    ap.add_argument("--policy")
    ap.add_argument("--scores-dir")
    ap.add_argument("--thresholds-dir")
    ap.add_argument("--out")
    ap.add_argument("--n-boot", type=int)
    ap.add_argument("--rerun-reason")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    for key in ("policy", "scores_dir", "thresholds_dir", "out"):
        if getattr(a, key) is not None:
            cfg[key] = getattr(a, key)
    if a.n_boot is not None:
        cfg["bootstrap"]["n_boot"] = a.n_boot
    split = a.split or cfg["split"]
    res = evaluate(cfg, split, a.rerun_reason)
    for src, b in res["by_source"].items():
        print(f"[{src}] n={b['n_posts']} groups={b['n_groups']}")
        for m, r in b["rq1"].items():
            f = r["macro_f1"]
            lo, hi = f["low"], f["high"]
            ci = f"[{lo:.3f}, {hi:.3f}]" if lo is not None else "[n/a]"
            est = f"{f['estimate']:.3f}" if f["estimate"] is not None else "n/a"
            print(f"  {m}: macro-F1 {est} {ci}")


if __name__ == "__main__":
    main()
