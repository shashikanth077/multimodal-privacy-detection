"""Caption keyword baseline (D-095): the word list, the generated caption rules and the API path
that reads the caption while the served model sees the image only."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from ppc.api.service import Service
from ppc.api.upload import Upload
from ppc.models import keyword
from ppc.models.keyword import KeywordBaseline
from ppc.policy import generate
from ppc.policy.schema import Policy

REPO = Path(__file__).resolve().parents[1]
KW_POLICY = REPO / "policy" / "rules.interim-v0.4-kw.yaml"
CFG = REPO / "configs" / "interim" / "finevip_policy.yaml"
THRESHOLDS = REPO / "results" / "interim" / "v0.4" / "thresholds.json"


@pytest.fixture(scope="module")
def kb() -> KeywordBaseline:
    return KeywordBaseline.load()


@pytest.mark.parametrize(
    ("caption", "category"),
    [
        ("I have cancer and start chemo next week", "Health Condition"),
        ("Finally home after the hospital visit", "Health Condition"),
        ("Sunday prayers at the mosque", "Religious Beliefs"),
        ("My daughter's first day of school!", "Minors"),
        ("Call me on +44 7700 900123", "Personal Information"),
        ("New credit card arrived", "Financial Information"),
        ("Date night with my husband", "Sensitive Relationships"),
        ("Way too drunk last night", "Sensitive Behaviors"),
        ("Just finished my shift as a nurse", "Sensitive Occupations"),
    ],
)
def test_keywords_find_the_category(kb, caption, category) -> None:
    assert kb.scores(caption)[category] == 1.0
    assert category in kb.spans(caption)


@pytest.mark.parametrize("caption", ["", "Lovely sunset by the lake", "oh my god what a view"])
def test_harmless_captions_score_zero(kb, caption) -> None:
    assert sum(kb.scores(caption).values()) == 0.0


def test_spans_point_at_the_words(kb) -> None:
    cap = "I have cancer."
    ((start, end),) = kb.spans(cap)["Health Condition"]
    assert cap[start:end] == "cancer"


def test_baseline_covers_the_policy_categories(kb) -> None:
    assert set(kb.categories) == set(Policy.load(KW_POLICY).categories)


def test_generator_adds_caption_rules_only_with_a_caption_section() -> None:
    th = json.loads(THRESHOLDS.read_text())
    cfg = yaml.safe_load(CFG.read_text())
    with_kw = generate.build(th, cfg, version="x", status="interim")
    plain = generate.build(th, {k: v for k, v in cfg.items() if k != "caption"}, "x", "interim")
    caps = [r for r in with_kw["rules"] if r["id"].startswith("C")]
    assert len(caps) == len(th["categories"])
    assert all(r["when"]["evidence"] == ["caption"] for r in caps)
    imgs = [r for r in with_kw["rules"] if r["id"].startswith("I")]
    assert all(r["when"]["evidence"] == ["image", "both"] for r in imgs)
    # image thresholds are the same with and without the caption rules
    assert [r["when"]["score_at_least"] for r in imgs] == [
        r["when"]["score_at_least"] for r in plain["rules"]
    ]
    assert "caption_baseline" not in plain and "evidence" not in plain["rules"][0]["when"]


def test_committed_kw_policy_is_current() -> None:
    doc = generate.build(
        json.loads(THRESHOLDS.read_text()),
        yaml.safe_load(CFG.read_text()),
        version="interim-0.4-kw",
        status="interim",
    )
    committed = yaml.safe_load(KW_POLICY.read_text())
    assert committed == doc, "regenerate with python -m ppc.policy.generate (see the file header)"


@pytest.mark.parametrize("status", ["draft", "frozen"])
def test_thesis_policy_refuses_the_keyword_baseline(status) -> None:
    doc = yaml.safe_load(KW_POLICY.read_text()) | {"status": status}
    with pytest.raises(ValueError, match="caption keyword baseline"):
        Policy.model_validate(doc)


def test_serving_uses_the_kw_policy() -> None:
    serving = yaml.safe_load((REPO / "configs" / "serving.yaml").read_text())
    assert Policy.load(REPO / serving["policy"]).caption_baseline


class FakeImageModel:
    """Stands in for the ONNX image model: fixed, low scores for every category."""

    name = "fake-m1"
    variants = ("M1",)

    def __init__(self, categories, health=0.004):
        self.categories = list(categories)
        self.health = health

    def predict(self, image: bytes) -> dict[str, float]:
        return {c: (self.health if c == "Health Condition" else 0.01) for c in self.categories}


def service(health=0.004) -> Service:
    svc = Service.__new__(Service)
    svc.policy = Policy.load(KW_POLICY)
    svc.detector = FakeImageModel(svc.policy.categories, health)
    svc.keywords = KeywordBaseline.load(REPO / svc.policy.caption_baseline)
    return svc


def upload(caption: str, policy_on: bool = True) -> Upload:
    return Upload(
        image=b"img", image_type="image/png", caption=caption, variant="M1", policy_on=policy_on
    )


def test_cancer_caption_is_no_longer_fine_to_share() -> None:
    r = service().analyze(upload("I have cancer and start chemo next week"))
    assert r.action == "specific_warning"
    assert r.inputs_checked == ["image", "caption"]
    assert r.caption_baseline == "caption-keywords kw-1"
    (f,) = r.findings
    assert f.category == "Health Condition" and f.evidence == "caption"
    assert f.rule_id.startswith("C") and "caption" in f.reason
    assert [
        ("I have cancer and start chemo next week")[s.start : s.end] for s in f.caption_spans
    ] == [
        "cancer",
        "chemo",
    ]


def test_image_and_caption_together_are_marked_both() -> None:
    r = service(health=0.9).analyze(upload("Back at the hospital"))
    (f,) = r.findings
    assert f.evidence == "both" and f.rule_id.startswith("I")


def test_without_a_caption_only_the_image_is_checked() -> None:
    r = service().analyze(upload("   "))
    assert r.action == "no_warning"
    assert r.inputs_checked == ["image"] and r.caption_baseline is None


def test_policy_off_baseline_also_warns_on_the_caption() -> None:
    r = service().analyze(upload("chemo again", policy_on=False))
    assert r.action == "specific_warning"


def test_compare_keeps_the_image_view_free_of_the_caption() -> None:
    svc = service()
    up = upload("I have cancer")
    main = svc.analyze(up)
    views = {v.view: v for v in svc.compare(up, main)}
    assert views["image"].detector == "M1" and views["image"].action == "no_warning"
    assert views["caption"].detector == "KW" and views["caption"].available
    assert views["caption"].action == "specific_warning"
    assert "not a trained model" in views["caption"].reason
    assert not views["combined"].available


def test_score_file_has_the_m1_m4_format(tmp_path, monkeypatch) -> None:
    from ppc.data import manifest as mf

    df = pd.DataFrame(
        {
            "item_id": ["a", "b"],
            "group_id": ["p1", "p2"],
            "caption": ["chemo today", "sunny lake"],
            "labels": [["Health Condition"], []],
            "split": ["val", "val"],
            "dataset": ["prism", "prism"],
        }
    )
    monkeypatch.setattr(mf, "read", lambda path, expected_sha256=None: df)
    out = keyword.score_split(Path("m.parquet"), "val", tmp_path / "KW_seed0.parquet")
    s = pd.read_parquet(out).set_index("id")
    assert s.loc["a", "p_Health Condition"] == 1.0 and s.loc["a", "y_Health Condition"] == 1
    assert s.loc["b", "p_Health Condition"] == 0.0
    assert {"group", "split", "source"} <= set(s.columns)


def test_score_file_like_copies_posts_and_targets_of_m1(tmp_path, monkeypatch) -> None:
    from ppc.data import manifest as mf

    kb = keyword.KeywordBaseline.load()
    df = pd.DataFrame(
        {
            "item_id": ["a", "b", "c"],
            "group_id": ["p1", "p2", "p3"],
            "caption": ["chemo today", "sunny lake", None],
            "labels": [["Health Condition"], [], []],
            "split": ["val"] * 3,
            "dataset": ["prism"] * 3,
        }
    )
    monkeypatch.setattr(mf, "read", lambda path, expected_sha256=None: df)
    m1 = {"id": ["a", "b"], "group": ["p1", "p2"], "split": ["val", "val"]}
    m1 |= {"source": ["prism", "prism"], "expected_action": ["specific_warning", None]}
    for cat in kb.categories:
        m1[f"y_{cat}"] = [0, 0]
        m1[f"p_{cat}"] = [0.3, 0.3]
    m1["y_Health Condition"] = [1, 0]
    like = tmp_path / "M1_seed0.parquet"
    pd.DataFrame(m1).to_parquet(like)
    out = keyword.score_split(Path("m.parquet"), "val", tmp_path / "KW_seed0.parquet", like=like)
    s = pd.read_parquet(out).set_index("id")
    assert list(s.index) == ["a", "b"]  # same posts as M1, "c" left out
    assert s.loc["a", "p_Health Condition"] == 1.0 and s.loc["b", "p_Health Condition"] == 0.0
    assert s.loc["a", "expected_action"] == "specific_warning"


def test_score_file_refuses_the_test_split(tmp_path, monkeypatch) -> None:
    from ppc import guard

    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    with pytest.raises(Exception, match=r"policy-v1\.0"):
        keyword.score_split(Path("m.parquet"), "test", tmp_path / "x.parquet")
