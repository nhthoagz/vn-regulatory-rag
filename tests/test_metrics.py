"""Test thước đo và CI (SPEC §11): tất định, không phóng đại ý nghĩa thống kê."""

from __future__ import annotations

import math

import pytest

from src.evaluation.metrics import (
    answers_gold,
    bootstrap_ci,
    dcg,
    mrr_at_k,
    ndcg_at_k,
    paired_diff_ci,
    precision_at_k,
    recall_at_k,
)


def test_answer_gold_accepts_more_specific_citation_only() -> None:
    assert answers_gold({"DOC:D12"}, {"DOC:D12.K1.a"})
    assert answers_gold({"DOC:D12.K1"}, {"DOC:D12.K1.a"})
    assert answers_gold({"DOC:D12.K1"}, {"DOC:D12.K1"})
    assert not answers_gold({"DOC:D12"}, {"DOC:D120.K1"})
    assert not answers_gold({"DOC:D12.K1.a"}, {"DOC:D12.K1"})
    assert not answers_gold({"DOC:D12"}, {"OTHER:D12.K1"})


def test_dcg_and_ndcg_perfect_and_empty() -> None:
    assert dcg([1, 1]) == pytest.approx(1.0 + 1 / math.log2(3))
    assert ndcg_at_k(["a", "b"], {"a", "b"}, k=2) == pytest.approx(1.0)
    assert ndcg_at_k(["a"], set(), k=10) == 0.0


def test_ndcg_rewards_earlier_hits() -> None:
    first = ndcg_at_k(["a", "x"], {"a"}, k=2)
    second = ndcg_at_k(["x", "a"], {"a"}, k=2)
    assert first > second > 0.0


def test_precision_recall_mrr() -> None:
    ranked = ["a", "b", "c"]
    assert precision_at_k(ranked, {"a"}, k=2) == 0.5
    assert recall_at_k(ranked, {"a", "b"}, k=3) == 1.0
    assert mrr_at_k(ranked, {"b"}, k=10) == 0.5
    assert mrr_at_k(ranked, {"z"}, k=10) == 0.0


def test_bootstrap_ci_is_deterministic_and_brackets_mean() -> None:
    values = [1.0, 0.0, 0.5, 0.5, 0.0, 1.0]
    first = bootstrap_ci(values, n_boot=200, seed=7)
    second = bootstrap_ci(values, n_boot=200, seed=7)
    assert first == second
    assert first["lo"] <= first["mean"] <= first["hi"]
    assert first["mean"] == pytest.approx(sum(values) / len(values), abs=1e-4)


def test_bootstrap_ci_degenerate() -> None:
    assert bootstrap_ci([]) == {"mean": 0.0, "lo": 0.0, "hi": 0.0}
    assert bootstrap_ci([0.3]) == {"mean": 0.3, "lo": 0.3, "hi": 0.3}


def test_paired_diff_detects_and_rejects() -> None:
    same = paired_diff_ci([0.1, 0.2, 0.3], [0.1, 0.2, 0.3], n_boot=200, seed=1)
    assert same["mean"] == 0.0
    assert same["significant"] is False

    better = paired_diff_ci([0.9, 0.8, 0.7], [0.1, 0.0, 0.2], n_boot=200, seed=1)
    assert better["mean"] > 0
    assert better["significant"] is True
    with pytest.raises(ValueError):
        paired_diff_ci([0.1], [0.1, 0.2])