# CP5 — Trả lời đủ toàn Điều

- Ngày: 2026-12-19.
- Artifact:
  - `results/eval_dev.json` sha256 `844b2af36267f7b584cd47679103fbf2167a773abe8916095ee60c4a5e13f159`
    (`generated_at` 2026-12-19T09:08:10Z)
  - `results/eval_test.json` sha256 `41f12049853dda855c983fd8317daae3beb5704dc82bd9300bc98c21af4b5920`
    (`generated_at` 2026-12-19T09:08:16Z)
  - `eval/qa_eval.jsonl` sha256 `9c87ec53…` (300 câu, không đổi)
- Cấu hình: BM25-only (`retrieval=bm25`, dense/reranker/llm disabled).

## 1. Vấn đề (phát hiện trên bản live)

- Hỏi "nội dung Điều 55 là gì?" chỉ trả 1 đoạn chính (`D55.K2.a`) + "Xem thêm" node_id của tối đa
  3 đoạn khác — thiếu nội dung 4/5 Điểm của Khoản 2 và Khoản 1, 3.
- Eval không bắt được vì `answers_gold` chỉ cần một node gold khớp.
- Vi phạm guard `qa-029` (`so_khong_co_trong_nguon: ['0']`): `first_quote` cắt chuỗi đúng giữa số
  ("…trong 0" từ "…02 tháng").

## 2. Thay đổi

- `src/core/pipeline.py`:
  - `CLAUSE_POINT_RE` + `Pipeline._wants_full_article`: phát hiện câu hỏi toàn Điều (có số Điều,
    không nêu Khoản/Điểm).
  - `Pipeline._same_article_chunks`: lấy toàn bộ leaf chunk cùng Điều, sort theo `node_id`.
  - `_qa`: khi hỏi toàn Điều có > 1 leaf, ghép toàn bộ thành câu trả lời, mỗi đoạn một trích dẫn,
    `node_ids`/guard tính trên toàn tập. Câu hỏi Khoản/Điểm cụ thể hoặc không nêu số Điều giữ nguyên.
  - `first_quote` cắt theo ranh giới từ (`_truncate_quote`), không cắt giữa số.
- `src/evaluation/metrics.py`: thêm `answers_gold_complete` (mọi gold đều được trích).
- `scripts/eval.py`: thêm `complete_rate` cho `article_lookup` và `fallback_article`.
- Test: `tests/test_pipeline_full_article.py` (8 test),
  `tests/test_api.py::test_ask_full_article_returns_all_points`.

## 3. Kết quả đo (dev 150 / test 150)

| Loại | dev | test |
|---|---|---|
| article_lookup | 1.0 (64/64), complete 1.0 | 1.0 (56/56), complete 1.0 |
| clause_lookup | 1.0 (20/20) | 1.0 (20/20) |
| fallback_article | 1.0 (5/5), complete 1.0 | 1.0 (15/15), complete 1.0 |
| nl_qa | 0.8511 (40/47) | 0.8302 (44/53) |
| oos | 0.5714 (8/14) | 0.1667 (1/6) |
| calc | 15/15 | 15/15 |
| vi phạm guard | 0 | 0 |

## 4. Lệnh kiểm tra

```
make check                               # 146 passed, 29 deselected; ruff + leak sạch
uv run --frozen pytest -q -m realdata    # exit 0
make eval-dev && make eval-test
```
