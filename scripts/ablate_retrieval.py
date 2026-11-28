"""Ablation retrieval trên chunk lá: bm25 / dense / linear / rrf cho từng model (SPEC §11).

Tune trên dev (quét alpha), chốt trên test với alpha đã chọn ở dev (`--alpha-from`).
Ghi `results/retrieval_ablation.json` (dev) và `results/retrieval_ablation_test.json` (test).
Chạy bằng nohup vì embedding CPU khá lâu.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from scripts.eval import load_jsonl, sha256_file
from src.common.paths import EVAL_DIR, INDEX_DIR, PROCESSED_DIR, REPO_ROOT, RESULTS_DIR
from src.evaluation.metrics import bootstrap_ci, mrr_at_k, ndcg_at_k, paired_diff_ci
from src.retrieval.bm25 import BM25Index
from src.retrieval.dense import DenseIndex
from src.retrieval.hybrid import linear_fuse, rrf_fuse

MODES = ("dense", "linear", "rrf")
ALPHA_GRID = tuple(round(step / 10, 1) for step in range(0, 11))


def score(rankings: list[list[str]], golds: list[set[str]]) -> tuple[dict, list[float]]:
    """Trả về (thống kê tổng hợp kèm CI95, nDCG@10 từng câu để paired diff)."""
    precision = recall = mrr = 0.0
    ndcgs: list[float] = []
    for ranked, gold in zip(rankings, golds, strict=True):
        precision += len(gold.intersection(ranked[:5])) / 5
        recall += len(gold.intersection(ranked)) / len(gold) if gold else 0.0
        ndcgs.append(ndcg_at_k(ranked, gold, 10))
        mrr += mrr_at_k(ranked, gold, 10)
    count = len(rankings) or 1
    summary = {
        "items": len(rankings),
        "p_at_5": round(precision / count, 4),
        "recall_at_10": round(recall / count, 4),
        "ndcg_at_10": round(sum(ndcgs) / count, 4),
        "ndcg_at_10_ci95": bootstrap_ci(ndcgs),
        "mrr_at_10": round(mrr / count, 4),
    }
    return summary, ndcgs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--models", nargs="+", default=["bge-m3", "e5-large"])
    parser.add_argument("--report", type=Path, default=RESULTS_DIR / "retrieval_ablation.json")
    parser.add_argument(
        "--alpha-from",
        type=Path,
        default=None,
        help="JSON ablation dev để lấy alpha đã chốt; không quét lại để chọn trên test",
    )
    args = parser.parse_args(argv)

    chunks = load_jsonl(PROCESSED_DIR / "chunks_leaf.jsonl")
    qa = load_jsonl(EVAL_DIR / "qa_eval.jsonl")
    items = [
        item
        for item in qa
        if item["type"] != "oos" and (args.split == "all" or item["split"] == args.split)
    ]
    queries = [item["question"] for item in items]
    golds = [set(item["gold_node_ids"]) for item in items]
    chunk_sha = sha256_file(PROCESSED_DIR / "chunks_leaf.jsonl")

    frozen_alphas: dict[str, float] = {}
    if args.alpha_from is not None and args.alpha_from.exists():
        prior = json.loads(args.alpha_from.read_text(encoding="utf-8"))
        for key, entry in prior.get("results", {}).items():
            if isinstance(entry, dict) and "chosen_alpha" in entry:
                frozen_alphas[key] = float(entry["chosen_alpha"])
        print(f"alpha chot tu dev: {frozen_alphas}", flush=True)

    bm25 = BM25Index().fit([chunk["text"] for chunk in chunks])

    def bm25_scores(query: str) -> dict[int, float]:
        scored = ((i, bm25.score_doc(query, i)) for i in range(bm25.doc_count))
        return {index: score for index, score in scored if score > 0}

    bm_scores = [bm25_scores(query) for query in queries]

    def to_ranked(pairs: list[tuple[int, float]], k: int = 10) -> list[str]:
        return [chunks[index]["node_id"] for index, _ in pairs[:k]]

    def ranked_from(scores: dict[int, float], k: int = 10) -> list[str]:
        ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:k]
        return [chunks[index]["node_id"] for index, _ in ordered]

    def bm_ranked(scores: dict[int, float]) -> list[str]:
        return to_ranked(sorted(scores.items(), key=lambda item: item[1], reverse=True))

    bm_rankings = [bm_ranked(scores) for scores in bm_scores]
    bm_summary, bm_ndcg = score(bm_rankings, golds)

    report: dict = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tier": "leaf",
        "split": args.split,
        "chunks": len(chunks),
        "chunks_sha256": chunk_sha,
        "qa_sha256": sha256_file(EVAL_DIR / "qa_eval.jsonl"),
        "items": len(items),
        "alpha_grid": list(ALPHA_GRID),
        "results": {"bm25": bm_summary},
    }
    print("bm25", bm_summary, flush=True)

    for key in args.models:
        print(f"build dense {key} ...", flush=True)
        dense = DenseIndex.build(
            texts=[chunk["text"] for chunk in chunks],
            chunk_ids=[chunk["node_id"] for chunk in chunks],
            model_key=key,
            chunk_sha=chunk_sha,
            cache_dir=INDEX_DIR,
        )
        dense_scores = [dict(h) for h in dense.search_batch(queries, top_k=20)]
        entry: dict = {"truncated": dense.truncated, "dim": int(dense.embeddings.shape[1])}

        entry["dense"], dense_ndcg = score([ranked_from(s) for s in dense_scores], golds)
        entry["dense"]["paired_vs_bm25"] = paired_diff_ci(dense_ndcg, bm_ndcg)

        sweep: dict[str, float] = {}
        for alpha in ALPHA_GRID:
            linear_rankings = [
                to_ranked(linear_fuse(bm, dn, alpha))
                for bm, dn in zip(bm_scores, dense_scores, strict=True)
            ]
            sweep[f"{alpha:.1f}"] = score(linear_rankings, golds)[0]["ndcg_at_10"]
        entry["alpha_sweep"] = sweep

        if key in frozen_alphas:
            chosen = frozen_alphas[key]
            entry["chosen_by"] = "frozen_from_dev"
        else:
            chosen = max(sweep, key=lambda name: sweep[name]) if sweep else "0.5"
            chosen = float(chosen)
            entry["chosen_by"] = "dev_sweep"
        entry["chosen_alpha"] = chosen

        linear_rankings = [
            to_ranked(linear_fuse(bm, dn, chosen))
            for bm, dn in zip(bm_scores, dense_scores, strict=True)
        ]
        entry["linear"], linear_ndcg = score(linear_rankings, golds)
        entry["linear"]["paired_vs_bm25"] = paired_diff_ci(linear_ndcg, bm_ndcg)

        rrf_rankings = [
            to_ranked(
                rrf_fuse(
                    [
                        [i for i, _ in sorted(bm.items(), key=lambda x: x[1], reverse=True)],
                        [i for i, _ in sorted(dn.items(), key=lambda x: x[1], reverse=True)],
                    ]
                )
            )
            for bm, dn in zip(bm_scores, dense_scores, strict=True)
        ]
        entry["rrf"], rrf_ndcg = score(rrf_rankings, golds)
        entry["rrf"]["paired_vs_bm25"] = paired_diff_ci(rrf_ndcg, bm_ndcg)

        report["results"][key] = entry
        for mode in MODES:
            print(f"{key}/{mode} alpha={chosen}", entry[mode], flush=True)

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"report: {args.report.resolve().relative_to(REPO_ROOT.resolve()).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
