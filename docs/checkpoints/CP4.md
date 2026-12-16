# CP4 — Ngưỡng OOS, sửa metric node-level & hiệu chỉnh joint

- Ngày chốt lại: 2026-12-16 (thay bản 2026-11-29; lý do: metric trả lời so sai cấp node và
  guard từ chối dùng ba giá trị coverage khác nhau ở runtime/eval/tune).
- Artifact:
  - `results/oos_thresholds.json` sha256 `cd73b6b4fff8635cf612c9045079f739d2afb64d4307fa9ec4379af84c770797`
  - `results/eval_dev.json` sha256 `2dcdba5418b018b5ddb8d3b266c7c6acbfac92fc8c44642588d2830d9516bb15`
  - `results/eval_test.json` sha256 `204f2e881acca010a9a78dd1e3ec345429fd6afa288f2397a9bb6f8f0e08bf62`
  - `config/thresholds.yaml` sha256 `ab24a3c2ed83842b28c5191937a136699f7410ebb5ad87b0d4b8bb8ce84ba645`
- Input: `eval/qa_eval.jsonl` sha256 `045a7830…` (240 câu: article 120, clause 40, fallback 20, oos 20, nl_qa 40; dev 120 / test 120);
  `data/processed/chunks_leaf.jsonl` sha256 `973e4ab6…`; `eval/calc_eval.jsonl` sha256 `95f6ae6d…`.
- Cấu hình serving đo ở đây: BM25-only, dense/reranker/llm disabled.

## 1. Ba lỗi đã sửa trong đợt này

1. **Metric trả lời so sai cấp node** (`scripts/eval.py` → `src/evaluation/metrics.py`):
   câu `nl_qa` có gold ở cấp Điều (ví dụ `18-VBHN-VPQH-2026:D117`) nhưng câu trả lời trích câu.
   Khoản con (`...:D117.K1`) nên bị tính sai. Nay `answers_gold` chấp nhận node trùng hoặc node
   con/cháu của gold (một chiều: trích cụ thể hơn gold là đúng; trích cha của gold thì không).
2. **Ba giá trị coverage không đồng nhất**: runtime 0.5, eval 0.5 nhưng Makefile truyền 0.85,
   tune 0.85. Nay `config/thresholds.yaml` là nguồn duy nhất (`bm25_min_score`, `bm25_min_coverage`),
   `Pipeline` đọc qua `calibrated_refusal_params()`, `scripts/eval.py` bỏ mặc định cứng, Makefile bỏ `--coverage 0.85`.
3. **Hiệu chỉnh chỉ quét ngưỡng score**: guard thực tế là `score < thr OR coverage < cov`.
   `scripts/tune_oos.py` nay quét đồng thời (score × coverage), lưu Pareto frontier.
   FPR chỉ tính trên câu trả lời được **thực sự đi qua guard** (`no_article`, 19 câu dev),
   không đếm 111 câu (phần lớn nêu "Điều N" nên không bao giờ qua guard).

## 2. Kết quả hiệu chỉnh trên dev

- `prior` 1.5 / 0.5: TPR 0.6667 (6/9), FPR 0.1579 (3/19).
- Chọn `max_tpr_within_fpr_tolerance`: `bm25_min_score=0.0`, `bm25_min_coverage=0.45`,
  TPR 0.6667 (6/9), FPR 0.0526 (1/19).
- `gate_met = false`: FPR 0.0526 vượt mục tiêu 0.05. Với n=19 câu qua guard, bước nhảy nhỏ nhất
  của FPR là 1/19 = 0.0526, nên "≤ 0.05" tương đương "0 lỗi" và TPR khi đó chỉ 0.3333 (3/9).
  Đã chọn dung sai 1 câu và ghi rõ, không che.

## 3. Trả lời trên bộ đề hiện tại (cấu hình ở §2)

| Loại | dev (đúng/tổng) | test (đúng/tổng) |
|---|---|---|
| article_lookup | 1.0 (58/58) | 1.0 (62/62) |
| clause_lookup | 1.0 (19/19) | 1.0 (21/21) |
| fallback_article | 1.0 (15/15) | 1.0 (5/5) |
| nl_qa | 0.5789 (11/19) | 0.5238 (11/21) |
| oos | 0.6667 (6/9) | **0.2727 (3/11)** |
| calc | 15/15 | 15/15 |
| vi phạm guard | 1 (`qa-029`) | 0 |

Retrieval BM25 không đổi: leaf dev nDCG@10 0.2457 [0.1852, 0.3078]; test 0.2887 [0.2131, 0.3657].

## 4. Giới hạn phải nói rõ

- **OOS không khái quát sang test** (dev 0.667 → test 0.273): ngưỡng chọn trên 9 câu OOS dev;
  phân bố coverage của câu OOS test cao hơn. Cần thêm câu OOS dev (≥ 50) và một guard relevance
  tốt hơn coverage thuần trước khi tuyên bố chống OOS.
- **Test split không còn nguyên sạch**: `eval_test.json` đã được xem ở các commit 2026-11-29 trước khi
  hiệu chỉnh, và bộ qa_eval có thêm 40 câu NL sau đó. Mọi số test ở đây chỉ là mô tả hiện trạng,
  không dùng để tune; cần đóng băng bộ test mới khi mở rộng dữ liệu.
- `nl_qa` 0.52–0.58 phần lớn là retrieval top-1 đúng Điều nhưng trích lệch Khoản/Điểm; chưa có reranker.

## 5. Lệnh tái tạo

```
make oos        # tune dev -> results/oos_thresholds.json + config/thresholds.yaml
make eval-dev   # -> results/eval_dev.json
make eval-test  # -> results/eval_test.json
sha256sum results/oos_thresholds.json results/eval_dev.json results/eval_test.json config/thresholds.yaml
```
