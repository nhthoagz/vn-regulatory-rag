# CP4 — Ngưỡng OOS, metric node-level, mở rộng bộ đề

- Ngày chốt lại: 2026-12-17 (bản mới nhất; thay bản 2026-12-16 sau khi thêm 60 câu NL).
- Artifact:
  - `results/oos_thresholds.json` sha256 `8b2c24761fcacd1b0db6467db726bf083c2f5a3be38bbda4a626e22807abc3fc`
  - `results/eval_dev.json` sha256 `7c537a2404d1e965d336be11304c9afad3c98e3ec7b7a5cfd1e21e395a60177e`
  - `results/eval_test.json` sha256 `cb879db82ec3f407c2b5b8869de7ed60f780b09a84e9aef0494a07c6789216e5`
  - `config/thresholds.yaml` sha256 `b7212f04b386bab0d946663cc460bb4df44cda341090994853219d816a89c9ab`
  - `eval/qa_eval.jsonl` sha256 `9c87ec539cc235446cece62ec06208febad9b76b5d9ad9fa5bbcba6dd4c217b0` (300 câu)
  - `eval/nl_questions.jsonl` sha256 `f2563e93…` (100 câu NL, `author: llm_draft`, `review_status: pending`)
- Cấu hình: BM25-only (`retrieval=bm25`, dense/reranker/llm disabled).

## 1. Mở rộng bộ đề

- Thêm 60 câu NL mới (từ 40 lên 100), đối chiếu nội dung từng chunk, gold là leaf chunk cùng một Điều,
  không câu nào chứa "Điều N", không trùng. Đã sửa 6 câu của lô 1 sau khi soát lại nội dung.
- `make golden`: 300 câu, dev 150 / test 150 (trong đó nl_qa 47 dev / 53 test; oos 14 dev / 6 test).
- `make oos` chạy lại trên dev vì split đổi.

## 2. Ngưỡng OOS (dev)

- `prior` 1.5/0.5: FPR 0.1064 (5/47), TPR 0.6429 (9/14).
- Chọn `max_tpr_within_fpr` (không cần dung sai): `bm25_min_score=0.0`, `bm25_min_coverage=0.40`,
  FPR 0.0213 (1/47), TPR 0.5714 (8/14); `gate_met=true`.

## 3. Kết quả trả lời (dev 150 / test 150)

| Loại | dev | test |
|---|---|---|
| article_lookup | 1.0 (64/64) | 1.0 (56/56) |
| clause_lookup | 1.0 (20/20) | 1.0 (20/20) |
| fallback_article | 1.0 (5/5) | 1.0 (15/15) |
| nl_qa | 0.7660 (36/47) | 0.7170 (38/53) |
| oos | 0.5714 (8/14) | **0.0 (0/6)** |
| calc | 15/15 | 15/15 |
| vi phạm guard | 0 | 1 (`qa-029`) |

Retrieval BM25 leaf: dev nDCG@10 0.3831 [0.3120, 0.4521]; test 0.3506 [0.2878, 0.4152].

## 4. Giới hạn phải nói rõ

- **OOS không khái quát sang test** (dev 0.571 → test 0.0): 6 câu OOS test có coverage 0.41–0.73
  chồng lấn câu trả lời được; ngưỡng đơn giản trên BM25 không tách được. Cần thêm dữ liệu OOS dev
  và guard relevance tốt hơn (dense hoặc LLM) trước khi tuyên bố chống OOS.
- Ngưỡng coverage 0.40 thấp nên một số câu gần miền vẫn được trả lời.
- 60 câu NL mới do agent soạn, chưa human review.
- Test split từng bị xem trước đây; không coi là ước lượng độc lập.

## 5. Lệnh tái tạo

```
make golden     # 300 câu -> eval/qa_eval.jsonl (sha 9c87ec53…)
make oos        # tune dev -> results/oos_thresholds.json + config/thresholds.yaml
make eval-dev && make eval-test
```
