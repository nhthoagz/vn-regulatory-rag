# vn-regulatory-rag

Hỏi đáp và tính toán trên văn bản quy phạm tiếng Việt phân cấp (Chương > Mục > Điều > Khoản > Điểm),
trích dẫn kiểm chứng được bằng code; số liệu tính toán do tool `Decimal` sinh từ rule có câu trích nguyên văn.

- Miền đầu tiên: Bộ luật Lao động 2019 (45/2019/QH14); văn bản mặc định là bản hợp nhất
  18/VBHN-VPQH-2026, bổ sung 4 Điều bị thiếu trong bản scan (76–79) từ bản gốc kèm cảnh báo.
- Tài liệu: [SPEC.md](SPEC.md) · [PLAN.md](PLAN.md) · **[docs/FINAL_REPORT.md](docs/FINAL_REPORT.md)** ·
  [docs/checkpoints/CP4.md](docs/checkpoints/CP4.md) · [docs/demo.md](docs/demo.md) · [docs/deploy.md](docs/deploy.md).
- Dữ liệu luật, PDF và `.env` không nằm trong git; tái tạo bằng `make build` và `make rules`.

## Demo

```bash
source scripts/env.sh
make build && make rules     # nếu chưa có data/processed, data/index, rules
make serve                   # mở http://127.0.0.1:8000/
```

Trang `/` là demo tương tác (HTML + gọi API cùng origin): tab hỏi đáp có badge đã trả lời/từ chối,
badge cảnh báo nguồn và danh sách trích dẫn; tab tính lương làm thêm và nghỉ hằng năm.
Hướng dẫn quay demo và cách đóng gói Docker: [docs/demo.md](docs/demo.md).

## Kết quả đo hiện tại (2026-12-19, BM25-only, LLM tắt, không reranker)

Nguồn: `results/eval_dev.json` sha256 `844b2af3…`, `results/eval_test.json` sha256 `41f12049…`,
chi tiết cấu hình và bàn giao ở [docs/checkpoints/CP4.md](docs/checkpoints/CP4.md) và
[docs/checkpoints/CP5-full-article.md](docs/checkpoints/CP5-full-article.md).
Bộ đề: 300 câu (dev 150 / test 150), trong đó 100 câu `nl_qa` (40 cũ + 60 mới do agent soạn
và tự đối chiếu nội dung chunk, tất cả `author: llm_draft`, `review_status: pending`).

| Loại câu | dev đúng/tổng | test đúng/tổng |
|---|---|---|
| article_lookup (có "Điều N") | 64/64 | 56/56 |
| clause_lookup (có "Khoản x Điều N") | 20/20 | 20/20 |
| fallback_article (Điều 76–79, trích bản gốc + cảnh báo) | 5/5 | 15/15 |
| **nl_qa** (câu tự nhiên, không nêu số Điều) | **40/47 (0.851)** | **44/53 (0.830)** |
| **oos** (từ chối câu ngoài phạm vi) | **8/14 (0.571)** | **1/6 (0.167)** |
| calc (làm thêm giờ, phép năm) | 15/15 | 15/15 |
| vi phạm guard trích dẫn/số | 0 | 0 |

- Câu hỏi toàn Điều ("Điều N quy định gì?") trả về đủ mọi Khoản/Điểm của Điều, đúng thứ tự,
  mỗi đoạn có trích dẫn riêng. `complete_rate` (mọi leaf gold đều được trích) trong JSON:
  article_lookup dev 64/64 = 1.0, test 56/56 = 1.0; fallback_article dev 5/5 = 1.0, test 15/15 = 1.0.
- Vi phạm guard còn lại trước đây (`qa-029`, số `0` bị cắt giữa chừng bởi `first_quote`) đã sửa:
  `first_quote` giờ cắt theo ranh giới từ, không cắt giữa số.

- Retrieval BM25 (leaf): dev P@5 0.1147, nDCG@10 0.3831 [0.3120, 0.4521], MRR 0.3766 (136 câu);
  test P@5 0.1181, nDCG@10 0.3506 [0.2878, 0.4152], MRR 0.3373 (144 câu).
- Ngưỡng từ chối hiệu chỉnh trên dev: `bm25_min_score=0.0`, `bm25_min_coverage=0.40`
  (`config/thresholds.yaml`). Dev FPR 0.0213 (1/47 câu qua guard), TPR 0.5714 (8/14); `gate_met=true`.
- Ablation dense/linear/RRF trên bộ 300 câu (`results/retrieval_ablation.json` sha `2e3051ab…`,
  `_test.json` sha `c2406ca0…`): trên dev linear bge-m3 α=0.6 nDCG@10 0.4446 (+6.15pp,
  CI [0.0107, 0.1086], có ý nghĩa) và e5-large 0.4384 (+5.53pp, CI [0.0002, 0.1107]);
  trên test chênh lệch dương nhưng CI chứa 0 (bge-m3 linear 0.3556 vs BM25 0.3506;
  e5-large 0.3640 vs 0.3506). Serving mặc định vẫn BM25 (không cần model); `/ask` nhận
  `mode=linear|dense|rrf` khi có dense.
- **Đọc số cho đúng**: câu nêu "Điều N" được tra theo regex và nay trả về đủ mọi Khoản/Điểm của Điều
  (`complete_rate` = 1.0), nhưng vẫn là tra cứu theo số Điều chứ không phải hiểu ngôn ngữ. Điểm yếu thật còn lại:
  **OOS không khái quát sang test** (dev 0.571 → test 0.167; câu OOS test vẫn có coverage cao chồng lấn câu
  trả lời được); `nl_qa` 0.83–0.85. Chi tiết giới hạn: CP4 §4 và FINAL_REPORT.

## Demo công khai

**https://vn-regulatory-rag.onrender.com/** — API + trang hỏi đáp, chạy miễn phí trên Render
(free web service, Docker; đã bật keepalive bằng GitHub Actions ping `/health` mỗi 5 phút để không ngủ; nếu bị ngủ, request đầu tiên chậm ~50 s).

- `GET /health` → `{"status":"ok","chunks":1603,"nodes":2175,"rules":13}`
- `POST /ask` · `POST /calc/overtime` · `POST /calc/leave` · `GET /` (trang demo).
- Trang tổng quan tĩnh (Hugging Face Static Space):
  https://ruhua2305-vn-regulatory-rag.static.hf.space/
- Văn bản luật **không** nằm trong repo/image: lúc container khởi động,
  `scripts/render_bootstrap.py` tải artifact từ HF Dataset private `ruhua2305/vn-regulatory-rag-data`
  bằng secret `HF_TOKEN` (`DATA_REPO_ID`).
- Triển khai lại: `make deploy-render` (Render API) · chi tiết: `docs/deploy.md` §7–8.

## Chạy kiểm tra

```bash
source scripts/env.sh
make check        # ruff + leak + pytest nhanh (146 passed, 29 deselected)
make t T=tests/test_api.py
make eval-dev     # ngưỡng lấy từ config/thresholds.yaml
```

## Cấu trúc ngắn

- `src/ingest/`: loader pdfplumber, parser Chương/Điều/Khoản/Điểm, chunker.
- `src/retrieval/`, `src/retrieve/`: BM25 (2 trường), dense (bge-m3, e5-large), hybrid linear/RRF.
- `src/core/`: pipeline trả lời extractive, guard 3 luật, tool `Decimal` (overtime, annual leave), rules có evidence.
- `src/api/app.py`: FastAPI (`/`, `/health`, `/ask`, `/calc/overtime`, `/calc/leave`); `src/ui/index.html`: demo.
- `scripts/`: OCR, build, rules, golden, eval, ablate, tune_oos, check_leak.
- `results/`: JSON kết quả kèm timestamp/sha; `eval/`: bộ đề (sinh bằng template/LLM nháp, `author: llm`,
  **chưa có người kiểm duyệt tay**).

## Giới hạn đã biết

- Không hứa "không ảo giác"; guard kiểm tập node_id được trích, trạng thái fallback và mọi con số phải có trong nguồn/tool.
  Trích đúng nhưng diễn giải sai không bị bắt.
- Bản hợp nhất thiếu trang in 33–34 (mất Điều 76–79): trả từ bản gốc kèm cảnh báo; chưa biết VBHN có sửa 4 Điều này hay không.
- Bộ đề do agent sinh; split test đã bị xem ở các lần chạy trước, không còn "đóng băng sạch".
- OCR là nguồn gốc của một số lỗi chữ (ví dụ `Điêu`, `hăng tuân`) đã thấy trong trích dẫn.
