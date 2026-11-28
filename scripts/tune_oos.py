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
from src.core.pipeline import ARTICLE_RE, DEFAULT_THRESHOLD
from src.retrieval.bm25 import BM25Index

THRESHOLDS_YAML = CONFIG_DIR / "thresholds.yaml"


def refusal_curve(
    records: list[dict], coverage: float, thresholds: list[float]
) -> list[dict]:
    """Với mỗi ngưỡng, tính FPR trên câu trả lời được và TPR trên câu ngoài phạm vi."""
    rows: list[dict] = []
    for threshold in thresholds:
        refused_answerable = answerable = refused_oos = oos = 0
        for record in records:
            refused = record["no_article"] and (
                record["score"] < threshold or record["coverage"] < coverage
            )
            if record["oos"]:
                oos += 1
                refused_oos += int(refused)
            else:
                answerable += 1
                refused_answerable += int(refused)
        rows.append(
            {
                "threshold": round(threshold, 4),
                "fpr": round(refused_answerable / answerable, 4) if answerable else 0.0,
                "tpr": round(refused_oos / oos, 4) if oos else 0.0,
                "refused_answerable": refused_answerable,
                "answerable": answerable,
                "refused_oos": refused_oos,
                "oos": oos,
            }
        )
    return rows


def select_threshold(rows: list[dict], max_fpr: float = 0.05) -> dict:
    """Chọn ngưỡng có TPR cao nhất trong giới hạn FPR; nếu không đạt thì tối đa Youden J."""
    within = [row for row in rows if row["fpr"] <= max_fpr]
    if within:
        return max(within, key=lambda row: (row["tpr"], -row["fpr"], row["threshold"]))
    return max(rows, key=lambda row: (row["tpr"] - row["fpr"], -row["fpr"], row["threshold"]))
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


def update_thresholds_yaml(threshold: float, report_ref: str) -> str:
    """Cập nhật ngưỡng đã hiệu chỉnh, giữ nguyên comment của file."""
    text = THRESHOLDS_YAML.read_text(encoding="utf-8")
    text = re.sub(r"^calibrated:.*$", "calibrated: true", text, count=1, flags=re.M)
    text = re.sub(
        r"^bm25_min_score:.*$", f"bm25_min_score: {threshold}", text, count=1, flags=re.M
    )
    text = re.sub(
        r"^calibration_run:.*$", f"calibration_run: {report_ref}", text, count=1, flags=re.M
    )
    THRESHOLDS_YAML.write_text(text, encoding="utf-8")
    return text
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--coverage", type=float, default=0.85)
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

    thresholds = sorted({record["score"] for record in records} | {0.0, DEFAULT_THRESHOLD})
    table = refusal_curve(records, args.coverage, thresholds)
    chosen = select_threshold(table, args.max_fpr)
    prior = next((row for row in table if row["threshold"] == round(DEFAULT_THRESHOLD, 4)), None)

    report = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "split": args.split,
        "coverage_threshold": args.coverage,
        "max_fpr": args.max_fpr,
        "items": len(items),
        "qa_sha256": sha256_file(EVAL_DIR / "qa_eval.jsonl"),
        "chunks_sha256": sha256_file(PROCESSED_DIR / "chunks_leaf.jsonl"),
        "prior_threshold": DEFAULT_THRESHOLD,
        "prior_row": prior,
        "chosen": chosen,
        "chosen_threshold": chosen["threshold"],
        "crosstab": crosstab(records, chosen["threshold"], args.coverage),
        "dense_min_cosine": None,
        "note": "Chi hieu chinh BM25 (pipeline bm25-only); dense/rerank de null.",
        "table": table,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"chon nguong: {chosen}")
    print(f"crosstab: {report['crosstab']}")
    print(f"prior {DEFAULT_THRESHOLD}: {prior}")
    print(f"report: {args.report.resolve().relative_to(REPO_ROOT.resolve()).as_posix()}")

    if not args.no_write_config:
        ref = args.report.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
        update_thresholds_yaml(chosen["threshold"], f"{ref}@{report['generated_at']}")
        print(f"da cap nhat {THRESHOLDS_YAML.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))