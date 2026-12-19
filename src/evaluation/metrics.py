"""Thước đo retrieval và CI (SPEC §11): nDCG@10, bootstrap CI95, chênh lệch paired.

Tất định: mỗi lần gọi với cùng seed cho cùng khoảng CI, nên số trong `results/*.json`
tái lập được. Dùng numpy nếu có (dense branch), nếu không thì thuần Python.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Sequence


def node_id_matches(gold_id: str, cited_id: str) -> bool:
    """Hai node_id có cùng "họ" không: trùng nhau, hoặc node này là tổ tiên của node kia.

    Câu hỏi có gold ở mức Điều mà hệ trích Khoản 2 của chính Điều đó vẫn là trả lời đúng
    (SPEC §7 cho phép trích ở mức chi tiết hơn). So sánh bằng tiền tố kèm dấu `.` để
    `D12` không khớp nhầm `D120`.
    """
    return gold_id == cited_id or cited_id.startswith(gold_id + ".")


def answers_gold(gold_ids: Iterable[str], cited_ids: Iterable[str]) -> bool:
    """Câu trả lời có trích đúng node gold (hoặc con/cháu của gold) không."""
    gold = list(gold_ids)
    cited = list(cited_ids)
    return any(node_id_matches(g, c) for g in gold for c in cited)


def answers_gold_complete(gold_ids: Iterable[str], cited_ids: Iterable[str]) -> bool:
    """True nếu MỌI gold node đều được trích (hoặc con của gold), không chỉ một phần.

    Dùng cho article_lookup/fallback_article: hỏi toàn Điều phải trả lời đủ mọi Khoản/Điểm;
    `answers_gold` (chỉ cần một khớp) không phát hiện được câu trả lời thiếu sót.
    """
    gold = list(gold_ids)
    cited = list(cited_ids)
    return bool(gold) and all(any(node_id_matches(g, c) for c in cited) for g in gold)


def dcg(relevances: Sequence[int]) -> float:
    """Discounted Cumulative Gain với gain nhị phân."""
    return sum(rel / math.log2(index + 2) for index, rel in enumerate(relevances))


def ndcg_at_k(ranked: Sequence[str], gold: set[str], k: int = 10) -> float:
    """nDCG@k nhị phân; gold rỗng trả 0.0 (câu không có đáp án không tính là đúng)."""
    if not gold:
        return 0.0
    gains = [1 if node_id in gold else 0 for node_id in ranked[:k]]
    best = dcg([1] * min(len(gold), k))
    return dcg(gains) / best if best else 0.0


def precision_at_k(ranked: Sequence[str], gold: set[str], k: int = 5) -> float:
    if not gold:
        return 0.0
    return len(gold.intersection(ranked[:k])) / k


def recall_at_k(ranked: Sequence[str], gold: set[str], k: int = 10) -> float:
    if not gold:
        return 0.0
    return len(gold.intersection(ranked[:k])) / len(gold)


def mrr_at_k(ranked: Sequence[str], gold: set[str], k: int = 10) -> float:
    for index, node_id in enumerate(ranked[:k]):
        if node_id in gold:
            return 1.0 / (index + 1)
    return 0.0


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def bootstrap_ci(
    values: Sequence[float],
    n_boot: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Bootstrap percentile CI cho trung bình. Trả mean + cận dưới/trên."""
    values = list(values)
    count = len(values)
    if count == 0:
        return {"mean": 0.0, "lo": 0.0, "hi": 0.0}
    if count == 1:
        only = float(values[0])
        return {"mean": only, "lo": only, "hi": only}
    rng = random.Random(seed)
    means = []
    for _ in range(n_boot):
        sample = [values[rng.randrange(count)] for _ in range(count)]
        means.append(sum(sample) / count)
    means.sort()
    low_index = int((alpha / 2) * (len(means) - 1))
    high_index = int((1 - alpha / 2) * (len(means) - 1))
    return {
        "mean": round(sum(values) / count, 4),
        "lo": round(means[low_index], 4),
        "hi": round(means[high_index], 4),
    }


def paired_diff_ci(
    a: Sequence[float],
    b: Sequence[float],
    n_boot: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, float]:
    """CI95 cho chênh lệch paired (a - b) trên cùng tập qid; không giao nhau với 0 là có ý nghĩa.

    SPEC §11 không nhận phần trăm cải thiện nếu CI chênh lệch chứa 0.
    """
    if len(a) != len(b):
        raise ValueError(f"paired_diff_ci cần cùng độ dài: {len(a)} vs {len(b)}")
    diffs = [float(x) - float(y) for x, y in zip(a, b, strict=True)]
    result = bootstrap_ci(diffs, n_boot=n_boot, seed=seed, alpha=alpha)
    result["significant"] = bool(result["lo"] > 0 or result["hi"] < 0)
    return result