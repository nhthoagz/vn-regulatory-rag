# CP4 — Ngưỡng OOS, metric node-level, mở rộng bộ đề

- Ngày chốt lại: 2026-12-18 (bản mới nhất; cập nhật sau khi review bản live trên Render).
- Artifact:
  - `results/oos_thresholds.json` sha256 `8b2c24761fcacd1b0db6467db726bf083c2f5a3be38bbda4a626e22807abc3fc`
  - `results/eval_dev.json` sha256 `844b2af36267f7b584cd47679103fbf2167a773abe8916095ee60c4a5e13f159`
  - `results/eval_test.json` sha256 `41f12049853dda855c983fd8317daae3beb5704dc82bd9300bc98c21af4b5920`
  - `config/thresholds.yaml` sha256 `e6487dff7f78b0ae90a9f59d85dbe1bcb23485dbeaad3346b424c10feb06b61c`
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
| nl_qa | 0.8511 (40/47) | 0.8302 (44/53) |
| oos | 0.5714 (8/14) | **0.1667 (1/6)** |
| calc | 15/15 | 15/15 |
| vi phạm guard | 0 | 0 |

`complete_rate` (mọi leaf gold đều được trích, thêm 2026-12-19 — xem CP5-full-article.md):
article_lookup dev 64/64 = 1.0, test 56/56 = 1.0; fallback_article dev 5/5 = 1.0, test 15/15 = 1.0.

Retrieval BM25 leaf: dev nDCG@10 0.3831 [0.3120, 0.4521]; test 0.3506 [0.2878, 0.4152].

## 4. Giới hạn phải nói rõ

- **OOS không khái quát sang test** (dev 0.571 → test 0.167): câu OOS test có coverage 0.41–0.73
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
