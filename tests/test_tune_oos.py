"""Test hiệu chỉnh ngưỡng OOS (T23): FPR tính trên câu qua guard, chọn theo joint sweep."""

from __future__ import annotations

from scripts.tune_oos import (
    crosstab,
    joint_curve,
    pareto_frontier,
    refusal_stats,
    select_joint,
)


def _record(
    score: float, coverage: float, *, oos: bool, gold: bool = False, no_article: bool = True
) -> dict:
    return {
        "score": score,
        "coverage": coverage,
        "oos": oos,
        "no_article": no_article,
        "gold_in_top1": gold,
    }


def test_refusal_stats_uses_guarded_answerable_denominator() -> None:
    records = [
        _record(5.0, 0.9, oos=False, no_article=False),
        _record(5.0, 0.9, oos=False),
        _record(0.5, 0.2, oos=False),
        _record(1.0, 0.9, oos=True),
    ]
    row = refusal_stats(records, threshold=0.0, coverage=0.85)
    assert row["answerable_guarded"] == 2
    assert row["refused_answerable"] == 1
    assert row["fpr"] == 0.5
    assert row["tpr"] == 0.0
    row = refusal_stats(records, threshold=1.5, coverage=0.85)
    assert row["tpr"] == 1.0
    assert row["refused_oos"] == 1


def test_refusal_stats_fpr_is_zero_when_no_guarded_question() -> None:
    records = [_record(5.0, 0.9, oos=False, no_article=False)]
    row = refusal_stats(records, threshold=0.0, coverage=0.5)
    assert row["answerable_guarded"] == 0
    assert row["fpr"] == 0.0


def test_joint_curve_and_frontier_drop_dominated_points() -> None:
    records = [_record(10.0, 0.9, oos=False), _record(1.0, 0.9, oos=True)]
    rows = joint_curve(records, thresholds=[0.0, 5.0, 20.0], coverages=[0.85])
    assert len(rows) == 3
    assert (rows[0]["fpr"], rows[0]["tpr"]) == (0.0, 0.0)
    assert (rows[1]["fpr"], rows[1]["tpr"]) == (0.0, 1.0)
    assert (rows[2]["fpr"], rows[2]["tpr"]) == (1.0, 1.0)
    frontier = pareto_frontier(rows)
    assert [(row["fpr"], row["tpr"]) for row in frontier] == [(0.0, 1.0)]


def test_select_joint_prefers_highest_tpr_within_max_fpr() -> None:
    rows = [
        {"threshold": 0.0, "coverage": 0.6, "fpr": 0.0, "tpr": 0.3, "answerable_guarded": 100},
        {"threshold": 5.0, "coverage": 0.6, "fpr": 0.04, "tpr": 0.6, "answerable_guarded": 100},
        {"threshold": 10.0, "coverage": 0.6, "fpr": 0.3, "tpr": 1.0, "answerable_guarded": 100},
    ]
    best, strategy = select_joint(rows, max_fpr=0.05)
    assert best["threshold"] == 5.0
    assert strategy == "max_tpr_within_fpr"


def test_select_joint_uses_one_error_tolerance_on_small_sample() -> None:
    rows = [
        {"threshold": 0.0, "coverage": 0.6, "fpr": 0.0, "tpr": 0.3, "answerable_guarded": 19},
        {"threshold": 8.0, "coverage": 0.45, "fpr": 0.0526, "tpr": 0.667, "answerable_guarded": 19},
        {
            "threshold": 17.5,
            "coverage": 0.35,
            "fpr": 0.1579,
            "tpr": 0.778,
            "answerable_guarded": 19,
        },
    ]
    best, strategy = select_joint(rows, max_fpr=0.05)
    assert best["threshold"] == 8.0
    assert strategy == "max_tpr_within_fpr_tolerance"


def test_crosstab_counts_every_answerable_once() -> None:
    records = [
        _record(5.0, 0.9, oos=False, gold=True),
        _record(0.1, 0.9, oos=False),
        _record(0.1, 0.9, oos=True),
    ]
    table = crosstab(records, threshold=1.0, coverage=0.3)
    assert sum(table.values()) == 2
    assert table["gold_in_top1_answered"] == 1
    assert table["gold_missing_refused"] == 1
