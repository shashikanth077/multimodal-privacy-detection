import math

import pytest
from pydantic import ValidationError

from ppc.data.links import classify, report
from ppc.labels.agreement import cohen_kappa, per_category
from ppc.labels.mapping import MappingRow, MappingTable

TIER = "Tsaprazlis et al. (2026), PII tier"


def row(**kw) -> MappingRow:
    base = dict(
        source_dataset="finevip",
        source_label="doc",
        unit="image",
        decision="map",
        target_category="address_or_identifier",
        risk_tier="high",
        tier_source=TIER,
        reason="document text identifies a person",
    )
    base.update(kw)
    return MappingRow(**base)


def test_profile_label_cannot_be_copied_to_posts() -> None:
    with pytest.raises(ValidationError, match="profile-level"):
        row(source_dataset="prism", source_label="location", unit="profile")
    ok = row(
        source_dataset="prism",
        source_label="location",
        unit="profile",
        requires_post_evidence="true",
    )
    t = MappingTable([ok])
    assert t.apply("prism", ["location"]) == []  # profile target alone: no post label
    assert t.apply("prism", ["location"], post_evidence=["location"]) == ["address_or_identifier"]


def test_mapped_row_needs_tier_and_source() -> None:
    with pytest.raises(ValidationError):
        row(tier_source="")


def test_excluded_row_needs_reason_and_no_target() -> None:
    with pytest.raises(ValidationError):
        row(decision="exclude", reason="  ", target_category="", risk_tier="", tier_source="")
    with pytest.raises(ValidationError):
        row(decision="exclude")
    ex = row(
        decision="exclude",
        target_category="",
        risk_tier="",
        tier_source="",
        reason="no safe counterpart in the other dataset",
    )
    assert MappingTable([ex]).apply("finevip", ["doc"]) == []


def test_one_tier_per_category_and_no_duplicates() -> None:
    with pytest.raises(ValueError, match="two risk tiers"):
        MappingTable([row(), row(source_label="card", risk_tier="low")])
    with pytest.raises(ValueError, match="duplicate"):
        MappingTable([row(), row()])


def test_unmapped_and_unknown_labels() -> None:
    t = MappingTable([row()])
    assert t.unmapped("finevip", ["doc", "face"]) == ["face"]
    with pytest.raises(KeyError):
        t.apply("finevip", ["face"])


def test_kappa_known_values() -> None:
    assert cohen_kappa([True, False, True, False], [True, False, True, False]) == 1.0
    # classic example: po=0.7, pe=0.5 -> kappa 0.4
    a = [True] * 5 + [False] * 5
    b = [True] * 4 + [False] + [True] * 2 + [False] * 3
    assert math.isclose(cohen_kappa(a, b), 0.4)
    assert cohen_kappa([False, False], [False, False]) is None


def test_per_category_uses_shared_items_only() -> None:
    a = {"1": {"x"}, "2": set(), "3": {"x", "y"}}
    b = {"1": {"x"}, "2": {"y"}, "4": {"x"}}
    res = per_category(a, b)
    assert res["n_items"] == 2
    assert res["categories"]["x"]["kappa"] == 1.0


def test_link_classification_and_report() -> None:
    assert [
        classify(200, None),
        classify(404, None),
        classify(403, None),
        classify(None, "ConnectTimeout"),
        classify(500, None),
    ] == ["ok", "gone", "forbidden", "error", "other"]
    r = report({"a": "ok", "b": "gone", "c": "ok"})
    assert r["total_unique_urls"] == 3 and r["share_ok"] == pytest.approx(0.6667)
