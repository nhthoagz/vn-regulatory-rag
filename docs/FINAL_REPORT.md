# Báo cáo cuối — vn-regulatory-rag

Cập nhật 2026-12-16. Mọi số dưới đây copy từ artifact trong `results/` và `docs/checkpoints/CP4.md`.

## 1. Dữ liệu và ingest

Nguồn: `results/parse_stats.json` (`generated_at` 2026-11-27T23:58:16Z,
sha256 `0f9f161960d467f42b2f5c0b0076969b5d584310218a0d9c5b61105c55bcc84a`);
OCR: `results/ocr_report.json` (86/86 và 83/83 trang đạt ≥ 50 ký tự).

| Văn bản | Trang | Chương | Điều | Khoản | Điểm | Node | Điều thiếu |
|---|---|---|---|---|---|---|---|
| `18-VBHN-VPQH-2026` (mặc định) | 86 | 17 | 216 | 595 | 253 | 1104 | `[76, 77, 78, 79]` |
| `45-2019-QH14` (bản gốc) | 83 | 17 | 220 | 585 | 228 | 1071 | — |

- Bản hợp nhất **mất trang in 33–34** nên thiếu Điều 76–79; `fallback_map.json` ánh xạ sang bản gốc kèm cảnh báo bắt buộc.
  Chưa biết bản hợp nhất có sửa 4 Điều này hay không — vì vậy luôn trả kèm cảnh báo.
- Bản scan còn đảo trang in 15/16; loader sắp lại theo số trang in.
- Chunk 3 tầng (tổng hai văn bản): leaf 1603, clause 1257, article 436.
- `rules/*.yaml`: 13 rule, mỗi rule có `evidence` nguyên văn; test kiểm `evidence ⊂ node.text`.

## 2. Kết quả trả lời (2026-12-16, BM25-only, LLM tắt)

Cấu hình: `bm25_min_score=0.0`, `bm25_min_coverage=0.45` (hiệu chỉnh trên dev; xem CP4).
Artifact: `results/eval_dev.json` sha256 `2dcdba5418b018b5ddb8d3b266c7c6acbfac92fc8c44642588d2830d9516bb15`;
`results/eval_test.json` sha256 `204f2e881acca010a9a78dd1e3ec345429fd6afa288f2397a9bb6f8f0e08bf62`.

| Loại | dev (đúng/tổng) | test (đúng/tổng) |
|---|---|---|
| article_lookup | 58/58 (1.0) | 62/62 (1.0) |
| clause_lookup | 19/19 (1.0) | 21/21 (1.0) |
| fallback_article | 15/15 (1.0) | 5/5 (1.0) |
| nl_qa | 11/19 (0.5789) | 11/21 (0.5238) |
| oos | 6/9 (0.6667) | 3/11 (0.2727) |
| calc | 15/15 | 15/15 |
| vi phạm guard | 1 (`qa-029`) | 0 |

Retrieval BM25: leaf dev nDCG@10 0.2457 [0.1852, 0.3078] (P@5 0.0937, R@10 0.336, MRR 0.2538);
test nDCG@10 0.2887 [0.2131, 0.3657] (P@5 0.0862, R@10 0.3739, MRR 0.2757).
Ablation dense/fusion (`results/retrieval_ablation.json` sha `bc301100…`, `_test.json` sha `27d5c2a2…`,
chạy 2026-11-29 trên bộ đề trước khi thêm 40 câu NL): dense đơn lẻ kém BM25; linear bge-m3 α=0.3
test +3.47pp nDCG@10 CI [0.0002, 0.0697] (sát biên); e5-large α=0.4 test +5.19pp CI chứa 0.
Header ablation (`results/header_ablation.json` sha `1ee09811…`): true 0.2209 vs none 0.0038 vs placebo 0.0058 nDCG@10.

## 3. Ba lỗi đã sửa ngày 2026-12-16 (xem CP4)

1. Metric trả lời so sai cấp node: gold cấp Điều bị tính sai khi hệ trích Khoản con.
   Sửa một chiều (`answers_gold`: trích node trùng hoặc con/cháu của gold).
2. Ba giá trị coverage khác nhau ở runtime/eval/tune → `config/thresholds.yaml` thành nguồn duy nhất.
3. Tune chỉ quét score → quét joint (score × coverage), lưu Pareto frontier; FPR chỉ tính trên 19 câu dev
   thực sự qua guard.

## 4. Giới hạn (không tô hồng)

- **OOS không khái quát**: dev 0.667 → test 0.273. Ngưỡng chọn trên 9 câu OOS dev; câu OOS test có coverage cao hơn.
  `gate_met=false` (FPR dev 0.0526 > 0.05). Cần thêm câu OOS dev và guard relevance tốt hơn trước khi tuyên bố chống OOS.
- **`nl_qa` 0.52–0.58**: phần lớn lỗi do trích lệch Khoản/Điểm dù top-1 đúng Điều; chưa có reranker, LLM tắt.
- **Test split không còn đóng băng sạch**: đã xem ở các lần chạy 2026-11-29 và bộ đề đổi sau đó; cần bộ test mới khi mở rộng.
- Không hứa "không ảo giác"; guard không bắt lỗi trích đúng nhưng diễn giải sai.
- Bộ đề do agent sinh (`author: llm`, chưa human review); nhóm câu có "Điều N" chỉ kiểm regex.
- Chưa deploy công khai (không có token HF); demo chạy cục bộ `make serve` → `/`.

## 5. Tái tạo

```bash
source scripts/env.sh
make ocr              # nếu chưa có *-ocr.pdf
make build rules golden
make oos              # -> results/oos_thresholds.json + config/thresholds.yaml
make eval-dev eval-test
make serve            # demo tại http://127.0.0.1:8000/
```
