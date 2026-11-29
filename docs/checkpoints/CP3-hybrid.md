# CP3 — Hybrid retrieval (dense + fusion)

- Ngày chốt: 2026-11-28, cập nhật 2026-11-29 (split dev/test 50/50, quét alpha, CI95 + paired diff)
- Artifact: `results/retrieval_ablation.json` (dev) sha256
  `bc301100db118f1d5f7a4cffbd0952835928e6e2a3067de7741815dc0ad0e615`;
  `results/retrieval_ablation_test.json` (test) sha256
  `27d5c2a226cfc3f71e77dbeaba1de995c9700f5b5de0de2330447f8a8001e439`
- Model: `BAAI/bge-m3` và `intfloat/multilingual-e5-large`, embed CPU (`EMBED_THREADS=4`),
  cache theo `sha256(chunks_leaf.jsonl)` = `973e4ab6c318…`, `max_seq_length=512`.
- Tập đo: dev 87 câu / test 93 câu trả lời được (loại OOS), tầng chunk `leaf` (1603 chunk),
  gold `eval/qa_eval.jsonl` sha256 `ae7ed07b…`.
- Quy trình: quét `alpha` 0.0–1.0 trên **dev**, chọn alpha, rồi chạy **test một lần** với
  `--alpha-from` (không chọn lại trên test).

## 1. Kết quả dev (87 câu) — dùng để chọn cấu hình

| Hệ | P@5 | R@10 | nDCG@10 [CI95] | MRR@10 | Δ nDCG vs BM25 [CI95] |
|---|---|---|---|---|---|
| BM25 | 0.0874 | 0.3151 | 0.2510 [0.1715, 0.3313] | 0.2538 | — |
| bge-m3 dense | 0.0851 | 0.2450 | 0.1691 [0.1157, 0.2241] | 0.1972 | -0.0819 [-0.1598, -0.0035] có ý nghĩa |
| bge-m3 linear (α=0.3) | 0.1103 | 0.3359 | 0.2644 [0.1891, 0.3372] | 0.2989 | +0.0133 [-0.0267, 0.0514] ns |
| bge-m3 rrf | 0.0690 | 0.2656 | 0.1996 [0.1342, 0.2644] | 0.2343 | -0.0515 [-0.1249, 0.0125] ns |
| e5-large dense | 0.0713 | 0.2641 | 0.1677 [0.1178, 0.2216] | 0.1802 | -0.0833 [-0.1566, -0.0088] có ý nghĩa |
| e5-large linear (α=0.4) | 0.1149 | 0.3572 | 0.2571 [0.1933, 0.3240] | 0.2782 | +0.0061 [-0.0408, 0.0509] ns |
| e5-large rrf | 0.0920 | 0.2656 | 0.2176 [0.1567, 0.2863] | 0.2601 | -0.0335 [-0.1052, 0.0337] ns |

Alpha chọn trên dev: bge-m3 → 0.3 (đỉnh 0.2644), e5-large → 0.4. `α=0.0` cho đúng số BM25, xác nhận
fusion không lệch.

## 2. Kết quả test (93 câu) — chốt một lần với alpha từ dev

| Hệ | P@5 | R@10 | nDCG@10 [CI95] | MRR@10 | Δ nDCG vs BM25 [CI95] |
|---|---|---|---|---|---|
| BM25 | 0.0731 | 0.2592 | 0.1926 [0.1294, 0.2588] | 0.1995 | — |
| bge-m3 dense | 0.0968 | 0.2057 | 0.1553 [0.1083, 0.2013] | 0.2135 | -0.0373 [-0.1086, 0.0318] ns |
| bge-m3 linear (α=0.3) | 0.1011 | 0.2851 | 0.2273 [0.1668, 0.2905] | 0.2791 | +0.0347 [0.0002, 0.0697] có ý nghĩa |
| bge-m3 rrf | 0.0796 | 0.2462 | 0.1795 [0.1255, 0.2308] | 0.2189 | -0.0131 [-0.0773, 0.0437] ns |
| e5-large dense | 0.0946 | 0.2311 | 0.1676 [0.1211, 0.2164] | 0.2286 | -0.0250 [-0.0964, 0.0460] ns |
| e5-large linear (α=0.4) | 0.1376 | 0.3382 | 0.2445 [0.1908, 0.3004] | 0.3191 | +0.0519 [-0.0034, 0.1059] ns |
| e5-large rrf | 0.1118 | 0.2607 | 0.1971 [0.1465, 0.2517] | 0.2485 | +0.0045 [-0.0602, 0.0661] ns |

## 3. Kết luận và giới hạn

- Dense **đơn lẻ kém BM25** và chênh lệch có ý nghĩa trên dev (-0.0819 cho bge-m3, -0.0833 cho e5):
  câu hỏi chứa số Điều nên BM25 khớp từ khoá chính xác.
- **Linear fusion** là cấu hình tốt nhất. Cải thiện theo nDCG@10 mong manh: bge-m3 α=0.3 trên test
  +3.47pp với CI [0.0002, 0.0697] (sát biên, về lý thuyết có ý nghĩa); e5-large α=0.4 có điểm cao nhất
  (0.2445, +5.19pp) nhưng CI [-0.0034, 0.1059] **chứa 0** → chưa kết luận có ý nghĩa.
- Nhưng theo P@5 và MRR thì hybrid tốt hơn rõ: test e5-large linear P@5 0.1376 vs BM25 0.0731 (×1.88),
  MRR 0.3191 vs 0.1995 (×1.60); bge-m3 linear P@5 0.1011, MRR 0.2791. Đây là chỗ bộ đề thiên về
  "có đúng đoạn vàng trong 5 đầu" hơn là xếp hạng tuyệt đối, nên P@5/MRR phản ánh trải nghiệm thật.
- Vì vậy **giữ mặc định serving `mode=bm25`** (nhẹ, không cần GPU, chạy được trên 4 GB VRAM), nhưng
  ghi nhận hybrid `mode=linear` là cấu hình tốt hơn về P@5/MRR nếu có ngân sách embed — chưa tuyên bố
  "tốt hơn" dựa trên nDCG@10 khi CI chứa 0.
- Chưa thử reranker cross-encoder (~1.1 GB, ngân sách VRAM 4 GB), chưa tune trọng số RRF.
- Đây là mức "hybrid chạy được + có số kèm CI", chưa phải mức tối ưu.

## 4. Điều kiện còn treo

Human review bộ đề chưa thực hiện — mọi số ở trên là trên bộ đề máy sinh (200 câu, 50/50 dev/test).
Bổ sung câu hỏi ngôn ngữ tự nhiên (không nêu số Điều) sẽ vừa giúp đo FPR của guard vừa công bằng hơn
cho dense.
