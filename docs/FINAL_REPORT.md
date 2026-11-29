# Báo cáo cuối — vn-regulatory-rag (CP1 → CP2)

Mọi con số dưới đây copy từ artifact trong `results/` và `data/`, kèm sha256 để kiểm lại.

## 1. Ingest

`results/parse_stats.json` — sha256 `0f9f161960d467f42b2f5c0b0076969b5d584310218a0d9c5b61105c55bcc84a`

| Văn bản | Trang | Chương | Điều | Khoản | Điểm | Node | Điều thiếu | Lỗi |
|---|---|---|---|---|---|---|---|---|
| `18-VBHN-VPQH-2026` (mặc định) | 86 | 17 | 216 | 595 | 253 | 1104 | `[76, 77, 78, 79]` | 0 |
| `45-2019-QH14` (bản gốc) | 83 | 17 | 220 | 585 | 228 | 1071 | — | 0 |

`data/ingest_report.json` — sha256 `afd899fa04dc838ebbcf5fa9362c9988ced2df6747f051d77f1a86a309378a84`

- Chunk 3 tầng: `leaf` 1603, `clause` 1257, `article` 436 (tổng hai văn bản).
- Bản hợp nhất thiếu 4 Điều vì bản scan **mất 2 trang in (33–34)**: số trang in nhảy 32 → 35 giữa
  pdf trang 32 và 33 (`scan_page_anomalies.missing_printed_pages`).
- Bản scan còn **đảo trang in 15/16** (`swapped_printed_pages`); loader sắp lại theo số trang in.
- `fallback_map.json` ánh xạ Điều 76–79 sang bản gốc kèm câu cảnh báo bắt buộc.
- Ngày hiệu lực từ câu trích: bản gốc 2021-01-01 (Điều 220), bản hợp nhất 2026-07-01
  (`effective_kind: derived_from_amending_law`).

## 2. Bộ đề và kết quả trả lời

`eval/qa_eval.jsonl` sha256 `ae7ed07bfdabb0c67e772afa68cc6d347185a92da72422e0f8426494a4a85e91`
(200 câu: 120 tra Điều, 40 tra Khoản, 20 Điều thiếu, 20 ngoài phạm vi)
`eval/calc_eval.jsonl` sha256 `95f6ae6d5b0dc7ff4c1012acb45702bdf92ae45c1d6fa4ed49320b56a10c5099`
(30 case)

Sinh bằng mẫu tất định (`generator: template_v1`). **Chưa được người dùng kiểm duyệt tay** (SPEC §11).
Chia dev/test **50/50 theo điều khoản** trong `scripts/make_golden.py`: mọi bản ghi cùng một điều luôn
về cùng một split (không rò rỉ), ghép tham lam theo số item → dev 100 / test 100, calc 15/15.

| Loại | dev (100 câu) | test (100 câu) |
|---|---|---|
| `article_lookup` | 1.00 (56) | 1.00 (64) |
| `clause_lookup` | 1.00 (21) | 1.00 (19) |
| `fallback_article` | 1.00 (10, trích bản gốc + cảnh báo) | 1.00 (10) |
| `oos` | 1.00 (13) | 0.857 (6/7) |
| `calc_*` | 15/15 | 15/15 |
| Vi phạm guard | 0 | 1 (`qa-029`) |

`results/eval_dev.json` sha256 `6e15f5bb5f23d21700fa93d93f7a17c53a89c708fb418ffd06e71f7e2de77c7f`;
`results/eval_test.json` sha256 `8538e5564ce90fecc414a374e64327598feafb4a5e7b19bfd23aa0927ee4a4e6`.
Ngưỡng từ chối `coverage=0.85` + raw-score `1.5`, hiệu chỉnh trên dev (§3c).
Câu test lọt guard: `qa-029` — số `0` trong câu trả lời không có trong nguồn trích.

## 3. Ablation header trích dẫn (BM25, không cần model)

`results/header_ablation.json` sha256 `1ee0981102d7ed9bbc1dd5010126feb3775ee2b6cdad642114c1b0846656c8bb`
(180 câu trả lời được, split `all`, gold sha `ae7ed07b…`)

| Header | P@5 | nDCG@10 | MRR@10 |
|---|---|---|---|
| `true` | 0.0800 | 0.2209 | 0.2257 |
| `none` | 0.0033 | 0.0038 | 0.0056 |
| `placebo` | 0.0056 | 0.0058 | 0.0103 |

Đọc số này cho đúng: (a) gold của câu "Điều N quy định gì?" là **toàn bộ node lá của Điều N** nên
Recall/P@5 mức node bị phạt; chất lượng trả lời thật đo ở `gold_cited` = 1.00. (b) Khoảng cách
true ≫ none/placebo phần lớn vì câu hỏi có chứa "Điều N" — header giúp khớp đúng số Điều; đây là
tác dụng thật của header nhưng không chứng minh header giúp hiểu ngữ nghĩa.

## 3b. Ablation retrieval đầy đủ: BM25 vs dense vs fusion (leaf)

Tune trên dev (quét alpha 0.0–1.0), chốt trên test một lần với `--alpha-from` (không chọn lại trên test).
CI95 là bootstrap percentile trên nDCG@10 từng câu (1000 lần, seed 42); Δ là paired diff trên cùng qid.

`results/retrieval_ablation.json` (dev, 87 câu) — sha256 `bc301100db118f1d5f7a4cffbd0952835928e6e2a3067de7741815dc0ad0e615`

| Hệ | P@5 | R@10 | nDCG@10 [CI95] | MRR@10 | Δ nDCG vs BM25 |
|---|---|---|---|---|---|
| BM25 | 0.0874 | 0.3151 | 0.2510 [0.1715, 0.3313] | 0.2538 | — |
| bge-m3 dense | 0.0851 | 0.2450 | 0.1691 [0.1157, 0.2241] | 0.1972 | -0.0819 (có ý nghĩa) |
| bge-m3 linear (α=0.3) | 0.1103 | 0.3359 | 0.2644 [0.1891, 0.3372] | 0.2989 | +0.0133 (ns) |
| bge-m3 rrf | 0.0690 | 0.2656 | 0.1996 [0.1342, 0.2644] | 0.2343 | -0.0515 (ns) |
| e5-large dense | 0.0713 | 0.2641 | 0.1677 [0.1178, 0.2216] | 0.1802 | -0.0833 (có ý nghĩa) |
| e5-large linear (α=0.4) | 0.1149 | 0.3572 | 0.2571 [0.1933, 0.3240] | 0.2782 | +0.0061 (ns) |
| e5-large rrf | 0.0920 | 0.2656 | 0.2176 [0.1567, 0.2863] | 0.2601 | -0.0335 (ns) |

`results/retrieval_ablation_test.json` (test, 93 câu) — sha256
`27d5c2a226cfc3f71e77dbeaba1de995c9700f5b5de0de2330447f8a8001e439`

| Hệ | P@5 | R@10 | nDCG@10 [CI95] | MRR@10 | Δ nDCG vs BM25 |
|---|---|---|---|---|---|
| BM25 | 0.0731 | 0.2592 | 0.1926 [0.1294, 0.2588] | 0.1995 | — |
| bge-m3 dense | 0.0968 | 0.2057 | 0.1553 [0.1083, 0.2013] | 0.2135 | -0.0373 (ns) |
| bge-m3 linear (α=0.3) | 0.1011 | 0.2851 | 0.2273 [0.1668, 0.2905] | 0.2791 | +0.0347 [0.0002, 0.0697] |
| bge-m3 rrf | 0.0796 | 0.2462 | 0.1795 [0.1255, 0.2308] | 0.2189 | -0.0131 (ns) |
| e5-large dense | 0.0946 | 0.2311 | 0.1676 [0.1211, 0.2164] | 0.2286 | -0.0250 (ns) |
| e5-large linear (α=0.4) | 0.1376 | 0.3382 | 0.2445 [0.1908, 0.3004] | 0.3191 | +0.0519 [-0.0034, 0.1059] (ns) |
| e5-large rrf | 0.1118 | 0.2607 | 0.1971 [0.1465, 0.2517] | 0.2485 | +0.0045 (ns) |

Đọc số cho đúng:
- **Dense đơn lẻ kém BM25** và chênh lệch có ý nghĩa trên dev (-8.19pp bge-m3, -8.33pp e5): câu hỏi
  chứa đúng số Điều ("Điều 98 …") nên BM25 khớp từ khoá rất mạnh.
- **Fusion linear là cấu hình tốt nhất**, nhưng cải thiện theo nDCG@10 mong manh: bge-m3 α=0.3 trên
  test +3.47pp với CI `[0.0002, 0.0697]` (sát biên); e5-large α=0.4 cao nhất 0.2445 (+5.19pp) nhưng CI
  `[-0.0034, 0.1059]` **chứa 0** → không kết luận có ý nghĩa.
- Theo P@5/MRR thì hybrid tốt hơn rõ: test e5-large linear P@5 0.1376 (×1.88 so BM25), MRR 0.3191
  (×1.60). RRF kém linear ở thiết lập này.
- Chưa có reranker; `max_seq_length=512` (cột `truncated` trong report ghi mức cắt).

## 3c. Hiệu chỉnh ngưỡng từ chối OOS (T23)

`results/oos_thresholds.json` sha256 `b91208245bf746a03f85767e250e58c92e8d4d6f2c7dbba65eb0cb199d550153`,
chạy trên dev, `coverage=0.85`.

| Ngưỡng raw-score | FPR (câu trả lời được bị từ chối) | TPR (OOS bị từ chối) |
|---|---|---|
| 0.0 | 0.0000 (0/87) | 1.0000 (13/13) |
| 1.5 (mặc định) | 0.0000 (0/87) | 1.0000 (13/13) |
| 26.3654 | 0.0000 (0/87) | 1.0000 (13/13) |

Kết luận trung thực: bảng **không tách được** — mọi câu trả lời được trong gold đều nêu "Điều N" nên
pipeline đi nhánh article và không qua guard điểm; việc từ chối OOS hoàn toàn do `coverage=0.85` làm.
Vì không có bằng chứng để đổi, `scripts/tune_oos.py` giữ mặc định `bm25_min_score: 1.5`
(`chosen_strategy: retained_default_no_separation`) và đánh dấu `calibrated: true` kèm con trỏ
`calibration_run`. Bảng chéo trên tập trả lời được: gold ở top-1 & trả lời 18, gold thiếu & trả lời 69,
0 trường hợp bị từ chối nhầm. Cần bổ sung câu hỏi ngôn ngữ tự nhiên để đo FPR thật.

## 4. Đã làm

- Ingest: pdfplumber, tách header/footer, sửa thứ tự trang, parse Chương/Mục/Điều/Khoản/Điểm,
  issue theo mức, chốt Điều thiếu ở cuối văn bản, `node_id` duy nhất 100%.
- Chunk 3 tầng + header (có `placebo`), sha256 tập chunk, cache key theo `chunk_sha`.
- `rules/*.yaml` sinh từ text, 13 rule (150/200/300%, 30/20%, 200/300/40 giờ, 12/14/16 ngày,
  +1 ngày/5 năm, khấu trừ 30%), mỗi rule có `evidence` nguyên văn và test `evidence ⊂ node text`.
- Retrieval BM25 thuần Python, lọc theo Điều, từ chối bằng IDF coverage; guard 3 luật; API FastAPI
  (`/health`, `/ask`, `/calc/overtime`, `/calc/leave`); eval harness; Dockerfile; CI.
- Chia bộ đề dev/test 50/50 theo điều khoản (`scripts/make_golden.py`), không rò rỉ (cùng Điều → cùng split).
- Ablation retrieval có CI95 (bootstrap percentile, seed 42) + paired diff; quét alpha trên dev, chốt test
  một lần với `--alpha-from`. Hiệu chỉnh ngưỡng OOS trên dev (`scripts/tune_oos.py`) ghi `calibrated: true`.

## 5. Chưa làm (lý do thật, không tô hồng)

- **Dense**: ĐÃ làm (bge-m3 + multilingual-e5-large, cache theo `chunk_sha`, embed CPU) + fusion
  `linear`/`rrf`, có CI95 + paired diff; số ở §3b. **Reranker cross-encoder**: chưa (thêm ~1.1 GB model).
- **LLM viết câu trả lời**: client OpenAI-compatible đã có (`src/core/llm.py`, 4 test) nhưng **chưa bật**
  vì `sudo` cần mật khẩu để cài Ollama → không cài phi tương tác được. Câu trả lời hiện là trích nguyên văn.
- **Calibration OOS**: đã chạy nhưng **không tách được** trên gold hiện tại (§3c) — cần bổ sung câu hỏi
  ngôn ngữ tự nhiên không nêu số Điều thì bảng ngưỡng↔FPR mới đo được FPR thật.
- **Gradio UI** (§10): có scaffold `src/ui/gradio_app.py` (import lazy), chưa cài `gradio` nên chưa chạy.
- Chưa làm: mở rộng cross-reference, tune trọng số RRF, human review bộ đề.
- Docker/CI mới ở mức file, **chưa chạy thật** (docker chưa cài; chưa xác nhận một lần CI xanh).

## 6. Tái tạo

```bash
make ocr            # nếu chưa có *-ocr.pdf (đã chạy: 86/86 và 83/83 trang đạt)
make build          # nodes/chunks/ingest_report/fallback_map
make rules          # rules/*.yaml có evidence nguyên văn
make golden         # eval/qa_eval.jsonl + eval/calc_eval.jsonl, chia dev/test 50/50
make eval           # eval-dev + eval-test
make fetch-models   # bge-m3 + multilingual-e5-large (embed CPU)
make ablate         # dev: quét alpha, ghi results/retrieval_ablation.json
make ablate-test    # test: dùng alpha từ dev, results/retrieval_ablation_test.json
make ablate-header  # results/header_ablation.json (BM25, không cần model)
make oos            # hiệu chỉnh ngưỡng OOS trên dev, ghi config/thresholds.yaml
make serve          # http://127.0.0.1:8000/docs
```

`rules/*.yaml`, `data/processed/`, `data/index/`, `data/ingest_report.json` không commit vì chứa
text luật (rule 4) — tái tạo bằng `make rules` và `make build`.

## 7. Danh mục artifact + sha256

| Artifact | sha256 |
|---|---|
| `results/parse_stats.json` | `0f9f161960d467f42b2f5c0b0076969b5d584310218a0d9c5b61105c55bcc84a` |
| `data/ingest_report.json` | `afd899fa04dc838ebbcf5fa9362c9988ced2df6747f051d77f1a86a309378a84` |
| `eval/qa_eval.jsonl` | `ae7ed07bfdabb0c67e772afa68cc6d347185a92da72422e0f8426494a4a85e91` |
| `eval/calc_eval.jsonl` | `95f6ae6d5b0dc7ff4c1012acb45702bdf92ae45c1d6fa4ed49320b56a10c5099` |
| `results/eval_dev.json` | `6e15f5bb5f23d21700fa93d93f7a17c53a89c708fb418ffd06e71f7e2de77c7f` |
| `results/eval_test.json` | `8538e5564ce90fecc414a374e64327598feafb4a5e7b19bfd23aa0927ee4a4e6` |
| `results/header_ablation.json` | `1ee0981102d7ed9bbc1dd5010126feb3775ee2b6cdad642114c1b0846656c8bb` |
| `results/retrieval_ablation.json` | `bc301100db118f1d5f7a4cffbd0952835928e6e2a3067de7741815dc0ad0e615` |
| `results/retrieval_ablation_test.json` | `27d5c2a226cfc3f71e77dbeaba1de995c9700f5b5de0de2330447f8a8001e439` |
| `results/oos_thresholds.json` | `b91208245bf746a03f85767e250e58c92e8d4d6f2c7dbba65eb0cb199d550153` |
| `config/thresholds.yaml` | `421abfc0999a714e41b77779af699b25c59db9d3c8d759be8dd6e84bc584e02b` |

Model đã tải (không commit): `BAAI/bge-m3`, `intfloat/multilingual-e5-large` trong `HF_HOME`.
Cache dense: `data/index/dense-{bge-m3,e5-large}-973e4ab6c318.npy` (1603×1024 float32, ~6.6 MB mỗi file).
