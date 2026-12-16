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

## Kết quả đo hiện tại (2026-12-16, BM25-only, LLM tắt, không reranker)

Nguồn: `results/eval_dev.json` sha256 `2dcdba54…`, `results/eval_test.json` sha256 `204f2e88…`,
chi tiết cấu hình và bàn giao ở [docs/checkpoints/CP4.md](docs/checkpoints/CP4.md).

| Loại câu | dev đúng/tổng | test đúng/tổng |
|---|---|---|
| article_lookup (có "Điều N") | 58/58 | 62/62 |
| clause_lookup (có "Khoản x Điều N") | 19/19 | 21/21 |
| fallback_article (Điều 76–79, trích bản gốc + cảnh báo) | 15/15 | 5/5 |
| **nl_qa** (câu tự nhiên, không nêu số Điều) | **11/19 (0.579)** | **11/21 (0.524)** |
| **oos** (từ chối câu ngoài phạm vi) | **6/9 (0.667)** | **3/11 (0.273)** |
| calc (làm thêm giờ, phép năm) | 15/15 | 15/15 |
| vi phạm guard trích dẫn/số | 1 (`qa-029`) | 0 |

- Retrieval BM25 (leaf): dev P@5 0.0937, nDCG@10 0.2457 [0.1852, 0.3078]; test P@5 0.0862,
  nDCG@10 0.2887 [0.2131, 0.3657]. Ablation dense/linear/RRF (bge-m3, e5-large) ở
  `results/retrieval_ablation*.json` (chạy trên bộ đề trước khi thêm 40 câu NL).
- Ngưỡng từ chối hiệu chỉnh trên dev: `bm25_min_score=0.0`, `bm25_min_coverage=0.45`
  (`config/thresholds.yaml`). FPR dev 0.0526 (1/19 câu qua guard) > mục tiêu 0.05 do cỡ mẫu; đã ghi rõ `gate_met=false`.
- **Đọc số cho đúng**: nhóm câu nêu "Điều N" chỉ kiểm regex + trích đúng điều, không phải hiểu ngôn ngữ.
  Điểm yếu thật là `nl_qa` (0.52–0.58) và `oos` không khái quát sang test (0.667 → 0.273).
  Chi tiết giới hạn: CP4 §4 và FINAL_REPORT.

## Chạy kiểm tra

```bash
source scripts/env.sh
make check        # ruff + leak + pytest nhanh (126 passed, 15 deselected)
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
- Chưa deploy công khai (không có token HF trong môi trường); demo chạy cục bộ + Dockerfile.
- OCR là nguồn gốc của một số lỗi chữ (ví dụ `Điêu`, `hăng tuân`) đã thấy trong trích dẫn.
