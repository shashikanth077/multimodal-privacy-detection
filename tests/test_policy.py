import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from pydantic import ValidationError

from ppc.evaluation import policy_metrics
from ppc.policy import thresholds
from ppc.policy.engine import CategoryScore, decide, matches
from ppc.policy.schema import Policy, Rule

REPO = Path(__file__).resolve().parents[1]
POLICY_FILES = sorted((REPO / "policy").glob("rules*.yaml"))
GOLDEN_FILES = sorted((REPO / "policy" / "golden").glob("*.yaml"))


def rule(**kw) -> dict:
    base = {
        "id": "R01",
        "category": "health",
        "risk": "high",
        "when": {"score_at_least": 0.6},
        "action": "specific_warning",
        "reason": "The post may reveal health.",
        "source": "Tsaprazlis et al. (2026)",
    }
    base.update(kw)
    return base


def policy(rules: list[dict], cats=None) -> Policy:
    return Policy.model_validate(
        {
            "version": "t",
            "status": "draft",
            "categories": cats or {"health": "high", "hobby": "low"},
            "baseline": {"warn_at_least": 0.5},
            "rules": rules,
        }
    )


# ------------------------------------------------------------------ schema
def test_policy_files_validate() -> None:
    assert POLICY_FILES, "no policy files found"
    for f in POLICY_FILES:
        Policy.load(f)


@pytest.mark.parametrize(
    "bad, msg",
    [
        (rule(category="hobby", risk="low", action="request_review"), "request_review"),
        (rule(risk="low"), "differs from the category tier"),
        (rule(category="faces"), "unknown category"),
        (rule(when={"score_at_least": 0.6, "score_below": 0.5}), "score_below"),
        (rule(action="no_warning"), "warning or a review"),
        (rule(reason="short"), "at least 10"),
        (rule(id="health-1"), "pattern"),
    ],
)
def test_invalid_rules_are_refused(bad, msg) -> None:
    with pytest.raises(ValidationError, match=msg):
        policy([bad])


def test_duplicate_ids_refused() -> None:
    with pytest.raises(ValidationError, match="unique"):
        policy([rule(), rule()])


def test_low_risk_review_allowed_only_with_disagreement() -> None:
    policy(
        [
            rule(
                category="hobby",
                risk="low",
                action="request_review",
                when={"score_at_least": 0.5, "disagreement_at_least": 0.4},
            )
        ]
    )


def test_exported_json_schema_is_current() -> None:
    assert json.loads((REPO / "policy" / "schema.json").read_text()) == Policy.model_json_schema()


# ------------------------------------------------------------------ one test per rule
ALL_RULES = [(f.name, r) for f in POLICY_FILES for r in Policy.load(f).rules]


@pytest.mark.parametrize("fname, r", ALL_RULES, ids=[f"{f}:{r.id}" for f, r in ALL_RULES])
def test_each_rule_fires_at_its_threshold_and_not_below(fname, r: Rule) -> None:
    ev = r.when.evidence[0]
    extra = {}
    if r.when.disagreement_at_least is not None:
        extra = {"score_image": 1.0, "score_text": 1.0 - r.when.disagreement_at_least}
    at = CategoryScore(category=r.category, score=r.when.score_at_least, evidence=ev, **extra)
    assert matches(r, at), f"{r.id} should fire at {r.when.score_at_least}"
    below = at.model_copy(update={"score": max(0.0, r.when.score_at_least - 0.01)})
    assert not matches(r, below), f"{r.id} must not fire below its threshold"
    others = [e for e in ("image", "caption", "both") if e not in r.when.evidence]
    for e in others:
        assert not matches(r, at.model_copy(update={"evidence": e}))
    if r.when.score_below is not None:
        assert not matches(r, at.model_copy(update={"score": r.when.score_below}))


# ------------------------------------------------------------------ golden cases
GOLDEN = [(f, c) for f in GOLDEN_FILES for c in yaml.safe_load(f.read_text())["cases"]]


@pytest.mark.parametrize("f, case", GOLDEN, ids=[c["id"] for _, c in GOLDEN])
def test_golden_case(f, case) -> None:
    pol = Policy.load(REPO / yaml.safe_load(f.read_text())["policy"])
    scores = [CategoryScore(**s) for s in case["scores"]]
    d = decide(pol, scores, case.get("policy_on", True))
    assert d.action == case["expect"]["action"]
    assert [x.rule_id for x in d.findings] == case["expect"]["rules"]


# ------------------------------------------------------------------ engine behaviour
def test_deterministic_and_reason_is_the_rule_text() -> None:
    p = policy(
        [
            rule(),
            rule(
                id="R02",
                when={"score_at_least": 0.8},
                action="request_review",
                reason="Please review: health condition.",
            ),
        ]
    )
    s = [CategoryScore(category="health", score=0.9, evidence="image")]
    a, b = decide(p, s), decide(p, s)
    assert a == b and a.action == "request_review" and a.findings[0].rule_id == "R02"
    assert a.findings[0].reason == "Please review: health condition."
    assert a.policy_version == "t"


def test_uncertain_band_and_disagreement() -> None:
    p = policy(
        [
            rule(id="R01", when={"score_at_least": 0.8}),
            rule(
                id="R02", action="request_review", when={"score_at_least": 0.5, "score_below": 0.8}
            ),
            rule(
                id="R03",
                category="hobby",
                risk="low",
                action="request_review",
                reason="Image and caption disagree about this.",
                when={"score_at_least": 0.3, "disagreement_at_least": 0.5},
            ),
        ]
    )
    band = decide(p, [CategoryScore(category="health", score=0.6, evidence="both")])
    assert band.action == "request_review" and band.findings[0].rule_id == "R02"
    sure = decide(p, [CategoryScore(category="health", score=0.85, evidence="both")])
    assert sure.action == "specific_warning"
    dis = CategoryScore(
        category="hobby", score=0.4, evidence="both", score_image=0.9, score_text=0.2
    )
    assert decide(p, [dis]).action == "request_review"
    assert decide(p, [dis.model_copy(update={"score_text": 0.6})]).action == "no_warning"


def test_unknown_category_is_an_error_not_silence() -> None:
    with pytest.raises(ValueError, match="not in policy"):
        decide(policy([rule()]), [CategoryScore(category="faces", score=0.9, evidence="image")])


def test_policy_off_uses_the_baseline_from_the_file() -> None:
    p = policy([rule()])
    d = decide(p, [CategoryScore(category="health", score=0.49, evidence="image")], False)
    assert d.action == "no_warning" and d.policy_version == "off"
    assert (
        decide(p, [CategoryScore(category="health", score=0.5, evidence="image")], False).action
        == "specific_warning"
    )


# ------------------------------------------------------------------ thresholds (RQ4)
def test_sweep_and_cost_choice() -> None:
    y = np.array([1, 1, 1, 0, 0, 0, 0, 0])
    p = np.array([0.9, 0.6, 0.3, 0.7, 0.2, 0.1, 0.1, 0.05])
    rows = {r["threshold"]: r for r in thresholds.sweep(y, p)}
    assert rows[0.5]["recall"] == pytest.approx(2 / 3) and rows[0.5]["false_warnings"] == 1
    cheap_miss = thresholds.choose(y, p, c_miss=1, c_false=1)
    dear_miss = thresholds.choose(y, p, c_miss=5, c_false=1)
    assert dear_miss["threshold"] <= cheap_miss["threshold"]  # costly misses → lower threshold
    assert dear_miss["missed"] == 0


def test_uncertain_band_lower_edge() -> None:
    y = np.array([1, 1, 1, 1, 0, 0])
    p = np.array([0.9, 0.8, 0.45, 0.35, 0.3, 0.1])
    assert thresholds.uncertain_band(y, p, upper=0.7, target_recall=1.0) == pytest.approx(0.35)
    assert thresholds.uncertain_band(y, p, upper=0.3, target_recall=1.0) == pytest.approx(0.29)
    y2, p2 = np.array([1, 1, 0]), np.array([0.9, 0.02, 0.1])  # a positive below the whole grid
    assert thresholds.uncertain_band(y2, p2, upper=0.7, target_recall=1.0) is None


def test_thresholds_refuse_anything_but_validation() -> None:
    df = pd.DataFrame({"split": ["val", "train"], "y_health": [1, 0], "p_health": [0.9, 0.1]})
    with pytest.raises(ValueError, match="validation only"):
        thresholds.run(df, {"health": "high"})
    res = thresholds.run(df[df["split"] == "val"], {"health": "high"})
    assert res["categories"]["health"]["chosen"]["threshold"] <= 0.9


# ------------------------------------------------------------------ RQ3 metrics
def test_agreement_missed_and_unnecessary() -> None:
    exp = ["no_warning", "specific_warning", "request_review", "no_warning"]
    act = ["specific_warning", "no_warning", "request_review", "no_warning"]
    r = policy_metrics.agreement(exp, act)
    assert r["agreement"] == 0.5 and r["missed_required"] == 1 and r["unnecessary"] == 1
    assert r["table_expected_by_actual"]["specific_warning"]["no_warning"] == 1


def test_consistency_across_seeds() -> None:
    runs = {
        0: ["no_warning", "request_review"],
        1: ["no_warning", "specific_warning"],
        2: ["no_warning", "request_review"],
    }
    assert policy_metrics.consistency(runs) == 0.5
    with pytest.raises(ValueError):
        policy_metrics.consistency({0: ["no_warning"]})


# ------------------------------------------------------------------ five actions (D-066)
def test_block_only_for_high_risk_and_never_in_a_band() -> None:
    with pytest.raises(ValueError, match="block is only allowed"):
        policy([rule(category="hobby", risk="low", action="block")])
    with pytest.raises(ValueError, match="uncertain band"):
        policy([rule(action="block", when={"score_at_least": 0.5, "score_below": 0.8})])
    assert policy([rule(category="hobby", risk="low", action="mask_redact")])


def test_severity_order_of_the_five_actions() -> None:
    from ppc.policy.schema import ACTIONS

    assert ACTIONS == ("no_warning", "specific_warning", "mask_redact", "request_review", "block")
    p = policy(
        [
            rule(id="R01", action="block", when={"score_at_least": 0.9}),
            rule(id="R02", action="mask_redact", when={"score_at_least": 0.5}),
            rule(id="R03", category="hobby", risk="low", action="mask_redact"),
        ]
    )
    s = CategoryScore(category="health", score=0.95, evidence="image")
    assert decide(p, [s]).action == "block"
    assert decide(p, [s.model_copy(update={"score": 0.6})]).action == "mask_redact"


def test_every_policy_file_uses_only_the_three_thesis_actions() -> None:
    """D-071: the code accepts five actions (D-066), the thesis policies use three."""
    from pathlib import Path

    from ppc.policy.schema import THESIS_ACTIONS

    files = sorted(Path(__file__).resolve().parents[1].joinpath("policy").glob("rules*.yaml"))
    assert files
    for f in files:
        used = {r.action for r in Policy.load(f).rules}
        assert used <= set(THESIS_ACTIONS), f"{f.name}: {sorted(used - set(THESIS_ACTIONS))}"
