# Báo cáo cuối — vn-regulatory-rag

Cập nhật 2026-12-19. Mọi số dưới đây copy từ artifact trong `results/` và `docs/checkpoints/CP4.md`.

## 1. Dữ liệu và ingest

Nguồn: `results/parse_stats.json` (`generated_at` 2026-11-27T23:58:16Z,
sha256 `0f9f1619…`); OCR: `results/ocr_report.json` (86/86 và 83/83 trang đạt ≥ 50 ký tự).

| Văn bản | Trang | Chương | Điều | Khoản | Điểm | Node | Điều thiếu |
|---|---|---|---|---|---|---|---|
| `18-VBHN-VPQH-2026` (mặc định) | 86 | 17 | 216 | 595 | 253 | 1104 | `[76, 77, 78, 79]` |
| `45-2019-QH14` (bản gốc) | 83 | 17 | 220 | 585 | 228 | 1071 | — |

- Bản hợp nhất mất trang in 33–34 nên thiếu Điều 76–79; trả từ bản gốc kèm cảnh báo bắt buộc.
- Chunk 3 tầng (tổng hai văn bản): leaf 1603, clause 1257, article 436. `rules/*.yaml`: 13 rule có evidence nguyên văn.

## 2. Bộ đề sau khi mở rộng (2026-12-17)

- `eval/nl_questions.jsonl`: 100 câu (40 cũ + 60 mới), sha256 `f2563e93…`; tất cả `author: llm_draft`,
  `review_status: pending` — **chưa có người kiểm duyệt tay**.
- `eval/qa_eval.jsonl`: 300 câu, sha256 `9c87ec539cc235446cece62ec06208febad9b76b5d9ad9fa5bbcba6dd4c217b0`.
  Phân bố: `article_lookup` 120, `clause_lookup` 40, `fallback_article` 20, `oos` 20, `nl_qa` 100;
  dev 150 / test 150 (chia theo Điều).
- `eval/calc_eval.jsonl`: 30 case, sha256 `95f6ae6d…`.

## 3. Kết quả trả lời (BM25-only, LLM tắt, ngưỡng cov 0.40 / score 0.0)

`results/eval_dev.json` sha256 `844b2af3…` (`generated_at` 2026-12-19T09:08:10Z);
`results/eval_test.json` sha256 `41f12049…` (`generated_at` 2026-12-19T09:08:16Z).

| Loại | dev (đúng/tổng) | test (đúng/tổng) |
|---|---|---|
| article_lookup | 64/64 (1.0) | 56/56 (1.0) |
| clause_lookup | 20/20 (1.0) | 20/20 (1.0) |
| fallback_article | 5/5 (1.0) | 15/15 (1.0) |
| nl_qa | 40/47 (0.8511) | 44/53 (0.8302) |
| oos | 8/14 (0.5714) | 1/6 (0.1667) |
| calc | 15/15 | 15/15 |
| vi phạm guard | 0 | 0 |

`complete_rate` (mọi leaf gold đều được trích — bắt buộc cho câu hỏi toàn Điều):
article_lookup dev 64/64 = 1.0, test 56/56 = 1.0; fallback_article dev 5/5 = 1.0, test 15/15 = 1.0.

Retrieval BM25 leaf: dev P@5 0.1147, R@10 0.4674, nDCG@10 0.3831 [0.3120, 0.4521], MRR 0.3766 (136 câu);
test P@5 0.1181, R@10 0.4711, nDCG@10 0.3506 [0.2878, 0.4152], MRR 0.3373 (144 câu).

## 3b. Ablation retrieval (bộ 300 câu, leaf)

`results/retrieval_ablation.json` sha256 `2e3051abd14c46ddf67c958c98c49c9f3a00bd75bca34fd20a816514af76adbb` (dev 136 câu);
`results/retrieval_ablation_test.json` sha256 `c2406ca006394f2e8df9acd984c8054949e8e1056c4320821ce9fa33821afea0` (test 144 câu).

| Hệ (leaf) | dev nDCG@10 | test nDCG@10 | test MRR@10 |
|---|---|---|---|
| BM25 | 0.3831 | 0.3506 | 0.3373 |
| bge-m3 linear α=0.6 | 0.4446 (+6.15pp, CI [0.0107, 0.1086]) | 0.3556 (+0.51pp, CI chứa 0) | 0.3881 |
| e5-large linear α=0.6 | 0.4384 (+5.53pp, CI [0.0002, 0.1107]) | 0.3640 (+1.34pp, CI chứa 0) | 0.3776 |

Dev cho thấy fusion linear tốt hơn có ý nghĩa; test chỉ dương nhẹ, không có ý nghĩa thống kê. Vì vậy
serving mặc định vẫn BM25 (không cần tải model khi demo/Space); mode linear/dense/rrf dùng qua `/ask`.

## 3c. Triển khai công khai (2026-12-17)

**Demo đang chạy: https://vn-regulatory-rag.onrender.com/** (Render free web service, Docker).
Trang tổng quan tĩnh: https://ruhua2305-vn-regulatory-rag.static.hf.space/

- HF từ chối Docker Space trên gói free (`402 Payment Required`), nên chọn Render Free Web Service
  (750 giờ/tháng, ngủ sau ~15 phút, 512 MB RAM).
- Image không chứa văn bản luật: `scripts/render_bootstrap.py` tải artifact từ HF Dataset private
  `ruhua2305/vn-regulatory-rag-data` lúc container khởi động (secret `HF_TOKEN`, `DATA_REPO_ID`).
- Đo trên URL công khai (2 lần lặp, kết quả giống nhau):
  `GET /health` → `{chunks:1603, nodes:2175, rules:13}` HTTP 200;
  `POST /ask` trả lời kèm trích dẫn; `POST /calc/overtime` (50000 × 4h × 300%) → 600000
  với evidence nguyên văn từ `18-VBHN-VPQH-2026:D98.K1.c`.
- Tái triển khai: `make deploy-render` (Render API, idempotent); trạng thái: `make render-status`.

Lỗi đã gặp và cách sửa trong quá trình deploy: thiếu `httpx` (import của LLM client) làm app crash
lúc boot → thêm vào `Dockerfile.render`; Render trả `400` khi repo URL không fetch được → repo phải
public và truyền URL không có hậu tố `.git`.

## 3d. Sửa sau khi review bản live (2026-12-18)

- Thêm guard chitchat (`is_smalltalk`) và guard tỷ lệ token ngoài từ vựng (`bm25_max_oov_ratio=0.5`
  trong `config/thresholds.yaml`): câu "Xin chào", "Tạm biệt nhé", "Bạn là ai?" trước đây được
  trả lời bằng điều luật không liên quan (coverage=1.0 vì bỏ qua token OOV), nay bị từ chối.
- Ưu tiên văn bản mặc định khi tìm kiếm không nêu số Điều (`_default_doc_hits`) và khử trùng lặp
  trích dẫn: hết cảnh cùng một điều được trích hai lần từ VBHN và bản gốc; `nl_qa` tăng
  dev 0.766 → 0.851, test 0.717 → 0.830; `oos` test 0.0 → 0.167.
- Footer trang `/` sửa từ "Demo chạy cục bộ" thành mô tả đúng môi trường trực tuyến.

## 3e. Trả lời đủ toàn Điều (2026-12-19)

- Câu hỏi "Điều N quy định gì?" / "nội dung Điều N là gì?" (có số Điều, không nêu Khoản/Điểm)
  nay trả về **toàn bộ** leaf chunk của Điều, sort theo `node_id` (đúng thứ tự Khoản/Điểm), mỗi đoạn
  có trích dẫn riêng; `node_ids` gồm đủ mọi leaf của Điều, guard vẫn tính trên toàn tập đó.
- Câu hỏi nêu Khoản/Điểm cụ thể hoặc không nêu số Điều giữ nguyên hành vi cũ (1 đoạn chính + "Xem thêm").
- Thêm `complete_rate` vào `scripts/eval.py`: yêu cầu mọi leaf gold đều được trích (trước đây
  `answers_gold` chỉ cần một khớp nên che lỗi trả thiếu nội dung Điều 55).
- Sửa lỗi `first_quote` cắt giữa số ("…trong 0" từ "…02 tháng"), nguyên nhân vi phạm guard `qa-029`
  (`so_khong_co_trong_nguon: ['0']`) trước đây: giờ cắt theo ranh giới từ. Vi phạm guard test: 1 → 0.
- Bản live Render cần chờ deploy lại từ `origin/main` để có hành vi mới.

## 4. Giới hạn (không tô hồng)

- **OOS không khái quát sang test**: dev 0.571 → test 0.167. 6 câu OOS test có coverage 0.41–0.73,
  chồng lấn câu trả lời được, nên ngưỡng coverage trên dev không tách được. Cần thêm câu OOS dev
  và một guard relevance mạnh hơn (dense/LLM) trước khi tuyên bố chống OOS.
- **nl_qa 0.83–0.85**: còn lỗi trích lệch Khoản/Điểm; chưa reranker, LLM tắt.
- 60 câu NL mới do agent soạn từ nội dung chunk, chưa có người đọc duyệt nghĩa pháp lý.
- Test split không còn "đóng băng sạch" (đã xem ở các lần chạy trước); khi đổi bộ đề đã sinh lại
  và hiệu chỉnh lại ngưỡng trên dev, nhưng không nên coi điểm test là ước lượng độc lập.
- Không hứa "không ảo giác"; guard không bắt lỗi trích đúng nhưng diễn giải sai.
