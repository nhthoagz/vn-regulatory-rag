# CP2 — Retrieval + trả lời + guard (nhánh BM25)

- Ngày chốt: 2026-11-28, cập nhật 2026-11-29 sau khi chia lại dev/test 50/50
- Artifact: `results/eval_dev.json` sha256
  `6e15f5bb5f23d21700fa93d93f7a17c53a89c708fb418ffd06e71f7e2de77c7f`; `results/eval_test.json`
  sha256 `8538e5564ce90fecc414a374e64327598feafb4a5e7b19bfd23aa0927ee4a4e6`
- Ablation: `results/header_ablation.json` sha256
  `1ee0981102d7ed9bbc1dd5010126feb3775ee2b6cdad642114c1b0846656c8bb`
- Bộ đề: `eval/qa_eval.jsonl` sha256 `ae7ed07bfdabb0c67e772afa68cc6d347185a92da72422e0f8426494a4a85e91`
  (200 câu) + `eval/calc_eval.jsonl` sha256
  `95f6ae6d5b0dc7ff4c1012acb45702bdf92ae45c1d6fa4ed49320b56a10c5099` (30 case), mẫu tất định
  `template_v1`. **Chưa có human review** — điều kiện của CP3.

## 1. Trả lời (dev 100 câu / test 100 câu)

| Loại | dev | test |
|---|---|---|
| `article_lookup` | 1.00 (56) | 1.00 (64) |
| `clause_lookup` | 1.00 (21) | 1.00 (19) |
| `fallback_article` (Điều 76–79 → bản gốc + cảnh báo) | 1.00 (10) | 1.00 (10) |
| `oos` (ngoài phạm vi → từ chối) | 1.00 (13) | 0.857 (6/7) |
| `calc_*` (làm thêm giờ, nghỉ hằng năm) | 15/15 | 15/15 |
| Vi phạm guard | 0 | 1 (`qa-029`) |

Ngưỡng từ chối: IDF-coverage `0.85` + raw-score BM25 `1.5`. Ngưỡng điểm được hiệu chỉnh lại trên dev
nhưng bảng ngưỡng↔FPR không tách được (mọi câu trả lời được đều nêu "Điều N"), nên giữ mặc định —
`results/oos_thresholds.json`. Câu test lọt guard: `qa-029`, số `0` trong câu trả lời không có trong
nguồn trích.

## 2. Retrieval BM25 theo tầng chunk (items = câu trả lời được, không gồm OOS)

| Tầng | dev P@5 | dev nDCG@10 [CI95] | dev MRR | test P@5 | test nDCG@10 [CI95] | test MRR |
|---|---|---|---|---|---|---|
| leaf | 0.0874 | 0.2510 [0.1715, 0.3313] | 0.2538 | 0.0731 | 0.1926 [0.1294, 0.2588] | 0.1995 |
| clause | 0.1172 | 0.2984 [0.2132, 0.3773] | 0.2968 | 0.0925 | 0.2251 [0.1632, 0.2979] | 0.2366 |
| article | 0.0851 | 0.3367 [0.2497, 0.4232] | 0.2875 | 0.0688 | 0.2924 [0.2209, 0.3664] | 0.2370 |

Cách đọc: gold của câu "Điều N quy định gì?" là **toàn bộ node lá của Điều N**, nên P@5/Recall mức node
bị phạt nặng; chất lượng trả lời thật đo bằng `gold_cited` = 1.00 ở bảng §1.

## 3. Ablation header trích dẫn (BM25, 180 câu, split `all`)

| Header | P@5 | nDCG@10 | MRR@10 |
|---|---|---|---|
| `true` | 0.0800 | 0.2209 | 0.2257 |
| `none` | 0.0033 | 0.0038 | 0.0056 |
| `placebo` | 0.0056 | 0.0058 | 0.0103 |

Cảnh báo diễn giải: phần lớn chênh lệch đến từ việc câu hỏi có chứa "Điều N" nên khớp header;
kết quả này chứng minh header giúp khớp **số Điều**, không chứng minh giúp hiểu ngữ nghĩa.

## 4. Kết luận

**PASS** cho nhánh BM25/extractive ở mức bộ đề máy sinh: trả lời 1.00 trên dev, và trên test 1.00 cho
article/clause/fallback nhưng OOS 0.857 (1 câu lọt guard). Nhánh hybrid đã đo trên cùng gold — xem
`docs/checkpoints/CP3-hybrid.md`: cải thiện chỉ sát ngưỡng có ý nghĩa, chưa đủ để đổi mặc định serving.
