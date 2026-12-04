import numpy as np
import pytest

from ppc import guard
from ppc.evaluation import metrics


def test_train_and_val_always_allowed(monkeypatch) -> None:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    guard.assert_split_allowed("train")
    guard.assert_split_allowed("val")


def test_test_split_locked_without_policy_tag(monkeypatch) -> None:
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: False)
    with pytest.raises(guard.TestSplitLocked, match=r"policy-v1\.0"):
        guard.assert_split_allowed("test")
    monkeypatch.setattr(guard, "tag_exists", lambda tag, repo=guard.REPO: tag == "policy-v1.0")
    guard.assert_split_allowed("test")
    with pytest.raises(ValueError):
        guard.assert_split_allowed("holdout")


def test_policy_tag_does_not_exist_yet() -> None:
    assert guard.tag_exists("policy-v1.0") is False  # if this fails, Phase 4 is frozen


def test_perfect_and_known_scores() -> None:
    y = np.array([[1, 0], [0, 1], [1, 0], [0, 0]])
    s = np.array([[0.9, 0.1], [0.2, 0.8], [0.7, 0.3], [0.1, 0.2]])
    r = metrics.summarise(y, s, ["a", "b"])
    assert r["macro_f1"] == 1.0 and r["macro_ap"] == 1.0 and r["micro_f1"] == 1.0
    # one false positive on "b": precision 1/2, recall 1 -> F1 2/3
    s2 = s.copy()
    s2[3, 1] = 0.6
    r2 = metrics.summarise(y, s2, ["a", "b"])
    assert r2["per_category"]["b"]["f1"] == pytest.approx(2 / 3)


def test_average_precision_known_value() -> None:
    # ranking: pos, neg, pos -> precisions at hits 1/1 and 2/3 -> AP = (1 + 2/3) / 2
    assert metrics.average_precision(np.array([1, 0, 1]), np.array([0.9, 0.8, 0.7])) == (
        pytest.approx((1 + 2 / 3) / 2)
    )
    assert metrics.average_precision(np.array([0, 0]), np.array([0.5, 0.1])) is None


def test_category_without_positives_is_excluded_not_zero() -> None:
    y = np.array([[1, 0], [0, 0]])
    s = np.array([[0.9, 0.7], [0.1, 0.1]])
    r = metrics.summarise(y, s, ["a", "rare"])
    assert r["categories_without_positives"] == ["rare"]
    assert r["per_category"]["rare"]["ap"] is None
    assert r["macro_f1"] == 1.0  # macro over defined categories only


def test_positives_but_no_predictions_scores_zero() -> None:
    y = np.array([[1], [1]])
    r = metrics.summarise(y, np.array([[0.1], [0.2]]), ["a"])
    assert r["per_category"]["a"]["f1"] == 0.0 and r["per_category"]["a"]["precision"] == 0.0


def test_shape_mismatch_rejected() -> None:
    with pytest.raises(ValueError):
        metrics.summarise(np.zeros((2, 2)), np.zeros((2, 3)), ["a", "b"])
