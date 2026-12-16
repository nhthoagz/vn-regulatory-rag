"""Hiệu chỉnh ngưỡng từ chối OOS trên dev (T23, SPEC §11).

Duyệt ngưỡng raw-score BM25 top-1, báo bảng ngưỡng ↔ FPR (từ chối nhầm câu trả lời được)
↔ TPR (từ chối đúng câu ngoài phạm vi), bảng chéo "gold ở top-1 × hệ nói OOS", rồi ghi
ngưỡng đã chọn vào `config/thresholds.yaml`. Chỉ hiệu chỉnh BM25 vì pipeline đang chạy
bm25-only; ngưỡng dense/rerank để null (không bịa số).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from scripts.eval import load_jsonl, sha256_file
from src.common.paths import CONFIG_DIR, EVAL_DIR, PROCESSED_DIR, REPO_ROOT, RESULTS_DIR
from src.core.pipeline import ARTICLE_RE, DEFAULT_COVERAGE, DEFAULT_THRESHOLD
from src.retrieval.bm25 import BM25Index

THRESHOLDS_YAML = CONFIG_DIR / "thresholds.yaml"


def refusal_stats(records: list[dict], threshold: float, coverage: float) -> dict[str, float | int]:
    """FPR/TPR khi từ chối theo `score < threshold OR coverage < coverage`."""
    refused_answerable = answerable_guarded = refused_oos = oos = 0
    for record in records:
        guarded = record["no_article"]
        refused = guarded and (
            record["score"] < threshold or record["coverage"] < coverage
        )
        if record["oos"] and guarded:
            oos += 1
            refused_oos += int(refused)
        elif not record["oos"] and guarded:
            answerable_guarded += 1
            refused_answerable += int(refused)
    return {
        "threshold": round(threshold, 4),
        "coverage": round(coverage, 4),
        "fpr": round(refused_answerable / answerable_guarded, 4) if answerable_guarded else 0.0,
        "tpr": round(refused_oos / oos, 4) if oos else 0.0,
        "refused_answerable": refused_answerable,
        "answerable_guarded": answerable_guarded,
        "oos": oos,
        "refused_oos": refused_oos,
    }


def joint_curve(
    records: list[dict], thresholds: list[float], coverages: list[float]
) -> list[dict]:
    """Duyệt đồng thời ngưỡng raw-score và ngưỡng coverage.

    Guard thực tế là `score < thr OR coverage < cov`, nên hai tham số phải hiệu chỉnh
    cùng nhau; duyệt riêng từng trục sẽ chọn ra cấu hình từ chối nhầm câu ngôn ngữ tự
    nhiên (xem `results/oos_thresholds.json` lần chạy 2026-11-29).
    """
    return [
        refusal_stats(records, threshold, coverage)
        for coverage in coverages
        for threshold in thresholds
    ]


def pareto_frontier(rows: list[dict]) -> list[dict]:
    """Giữ các cấu hình không bị trội (TPR cao hơn, FPR không cao hơn).

    Bảng đầy đủ rất lớn; chỉ phần biên này là bằng chứng cần lưu kèm artifact.
    """
    ordered = sorted(rows, key=lambda row: (row["fpr"], -row["tpr"], row["coverage"]))
    frontier: list[dict] = []
    best_tpr = -1.0
    for row in ordered:
        if row["tpr"] > best_tpr:
            frontier.append(row)
            best_tpr = row["tpr"]
    return frontier


def select_joint(
    rows: list[dict], max_fpr: float = 0.05, tolerance_errors: int = 1
) -> tuple[dict, str]:
    """Chọn cấu hình TPR cao nhất với FPR trong mục tiêu, có dung sai liên tục.

    Cỡ mẫu nhỏ (vài chục câu dev đi qua guard) nên bước nhảy nhỏ nhất của FPR là
    1/n, thường lớn hơn 0.05. Dung sai `tolerance_errors` câu cho phép ngưỡng không
    bị ép về 0 lỗi (khi đó TPR sụp gần bằng 0). `strategy` ghi rõ có phải dùng dung
    sai hay không để tài liệu báo đúng FPR quan sát được.
    """
    tolerance: list[dict] = []
    for row in rows:
        guarded = row["answerable_guarded"]
        allowed = max_fpr + (tolerance_errors / guarded if guarded else 0.0)
        if row["fpr"] <= allowed:
            tolerance.append(row)
    pool = tolerance or rows
    best = max(
        pool,
        key=lambda row: (
            row["tpr"],
            -row["fpr"],
            -row["coverage"],
            -row["threshold"],
        ),
    )
    strategy = "max_tpr_within_fpr" if best["fpr"] <= max_fpr else "max_tpr_within_fpr_tolerance"
    return best, strategy


def crosstab(records: list[dict], threshold: float, coverage: float) -> dict[str, int]:
    """Bảng chéo trên câu trả lời được: gold có ở top-1 không × hệ có từ chối không."""
    table = {
        "gold_in_top1_refused": 0,
        "gold_in_top1_answered": 0,
        "gold_missing_refused": 0,
        "gold_missing_answered": 0,
    }
    for record in records:
        if record["oos"]:
            continue
        refused = record["no_article"] and (
            record["score"] < threshold or record["coverage"] < coverage
        )
        prefix = "gold_in_top1" if record["gold_in_top1"] else "gold_missing"
        table[prefix + ("_refused" if refused else "_answered")] += 1
    return table


def update_thresholds_yaml(threshold: float, coverage: float, report_ref: str) -> str:
    """Cập nhật ngưỡng đã hiệu chỉnh, giữ nguyên comment của file."""
    text = THRESHOLDS_YAML.read_text(encoding="utf-8")
    text = re.sub(r"^calibrated:.*$", "calibrated: true", text, count=1, flags=re.M)
    text = re.sub(
        r"^bm25_min_score:.*$", f"bm25_min_score: {threshold}", text, count=1, flags=re.M
    )
    text = re.sub(
        r"^bm25_min_coverage:.*$", f"bm25_min_coverage: {coverage}", text, count=1, flags=re.M
    )
    text = re.sub(
        r"^calibration_run:.*$", f"calibration_run: {report_ref}", text, count=1, flags=re.M
    )
    text = re.sub(
        r"^# calibrated:.*$",
        "# Trạng thái hiệu chỉnh do scripts/tune_oos.py ghi; không sửa tay.",
        text,
        count=1,
        flags=re.M,
    )
    THRESHOLDS_YAML.write_text(text, encoding="utf-8")
    return text
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--coverage", type=float, default=None)
    parser.add_argument("--report", type=Path, default=RESULTS_DIR / "oos_thresholds.json")
    parser.add_argument("--max-fpr", type=float, default=0.05)
    parser.add_argument("--no-write-config", action="store_true")
    args = parser.parse_args(argv)

    chunks = load_jsonl(PROCESSED_DIR / "chunks_leaf.jsonl")
    qa = load_jsonl(EVAL_DIR / "qa_eval.jsonl")
    items = [item for item in qa if args.split == "all" or item["split"] == args.split]
    index = BM25Index().fit([chunk["text"] for chunk in chunks])

    records: list[dict] = []
    for item in items:
        question = item["question"]
        hits = index.search(question, top_k=1)
        if hits:
            best = hits[0]
            score = float(best.score)
            coverage = index.idf_coverage(question, best.index)
            gold_in_top1 = chunks[best.index]["node_id"] in set(item["gold_node_ids"])
        else:
            score = 0.0
            coverage = 0.0
            gold_in_top1 = False
        records.append(
            {
                "qid": item["qid"],
                "oos": item["type"] == "oos",
                "no_article": ARTICLE_RE.search(question) is None,
                "score": score,
                "coverage": coverage,
                "gold_in_top1": gold_in_top1,
            }
        )

    score_grid = sorted(
        {round(record["score"] * 2) / 2 for record in records} | {0.0, DEFAULT_THRESHOLD}
    )
    coverage_grid = [round(step / 100, 2) for step in range(20, 91, 5)]
    frontier = pareto_frontier(joint_curve(records, score_grid, coverage_grid))
    chosen, strategy = select_joint(frontier, args.max_fpr)
    prior = refusal_stats(records, DEFAULT_THRESHOLD, DEFAULT_COVERAGE)

    answerable_scores = sorted(
        record["score"]
        for record in records
        if not record["oos"] and record["no_article"] and record["coverage"] >= chosen["coverage"]
    )
    oos_scores = sorted(
        record["score"]
        for record in records
        if record["oos"] and record["no_article"] and record["coverage"] >= chosen["coverage"]
    )
    score_stats = {
        "answerable_n": len(answerable_scores),
        "answerable_min": answerable_scores[0] if answerable_scores else None,
        "answerable_median": (
            answerable_scores[len(answerable_scores) // 2] if answerable_scores else None
        ),
        "oos_needing_score_n": len(oos_scores),
        "oos_max": oos_scores[-1] if oos_scores else None,
    }

    report = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "split": args.split,
        "max_fpr": args.max_fpr,
        "items": len(items),
        "qa_sha256": sha256_file(EVAL_DIR / "qa_eval.jsonl"),
        "chunks_sha256": sha256_file(PROCESSED_DIR / "chunks_leaf.jsonl"),
        "prior": prior,
        "chosen_strategy": strategy,
        "gate_met": chosen["fpr"] <= args.max_fpr,
        "chosen": chosen,
        "score_stats": score_stats,
        "chosen_threshold": chosen["threshold"],
        "chosen_coverage": chosen["coverage"],
        "crosstab": crosstab(records, chosen["threshold"], chosen["coverage"]),
        "dense_min_cosine": None,
        "note": "Chi hieu chinh BM25 (pipeline bm25-only); dense/rerank de null.",
        "frontier": frontier,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"chon cau hinh: {chosen}")
    print(f"crosstab: {report['crosstab']}")
    print(f"prior {DEFAULT_THRESHOLD}/{DEFAULT_COVERAGE}: {prior}")
    print(f"report: {args.report.resolve().relative_to(REPO_ROOT.resolve()).as_posix()}")

    if not args.no_write_config:
        ref = args.report.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
        update_thresholds_yaml(
            chosen["threshold"], chosen["coverage"], f"{ref}@{report['generated_at']}"
        )
        print(f"da cap nhat {THRESHOLDS_YAML.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))