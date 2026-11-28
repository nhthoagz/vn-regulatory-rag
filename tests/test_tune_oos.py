"""Test hiệu chỉnh ngưỡng OOS (T23): chọn ngưỡng đúng ràng buộc FPR, bảng chéo cộng đủ."""

from __future__ import annotations

from scripts.tune_oos import crosstab, refusal_curve, select_threshold


def _record(score: float, coverage: float, *, oos: bool, gold: bool = False) -> dict:
    return {
        "score": score,
        "coverage": coverage,
        "oos": oos,
        "no_article": True,
        "gold_in_top1": gold,
    }


def test_refusal_curve_monotone_in_threshold() -> None:
    records = [
        _record(5.0, 0.9, oos=False, gold=True),
        _record(1.0, 0.9, oos=True),
        _record(0.5, 0.2, oos=True),
    ]
    rows = refusal_curve(records, coverage=0.0, thresholds=[0.0, 1.0, 6.0])
    assert rows[0]["fpr"] == 0.0 and rows[0]["tpr"] == 0.0
    assert rows[1]["tpr"] == 0.5
    assert rows[2]["fpr"] == 1.0 and rows[2]["tpr"] == 1.0


def test_select_threshold_respects_max_fpr() -> None:
    rows = [
        {"threshold": 0.0, "fpr": 0.0, "tpr": 0.0},
        {"threshold": 1.0, "fpr": 0.02, "tpr": 0.5},
        {"threshold": 2.0, "fpr": 0.5, "tpr": 1.0},
    ]
    chosen = select_threshold(rows, max_fpr=0.05)
    assert chosen["threshold"] == 1.0
    assert chosen["tpr"] == 0.5


def test_select_threshold_falls_back_to_youden() -> None:
    rows = [
        {"threshold": 0.0, "fpr": 0.9, "tpr": 0.0},
        {"threshold": 1.0, "fpr": 0.6, "tpr": 0.9},
    ]
    chosen = select_threshold(rows, max_fpr=0.05)
    assert chosen["threshold"] == 1.0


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