# vn-regulatory-rag

Hỏi đáp và tính toán trên văn bản quy phạm tiếng Việt phân cấp (Chương > Mục > Điều > Khoản > Điểm),
với trích dẫn **kiểm chứng được bằng code** và số liệu tính toán do tool `Decimal` sinh ra.

- Miền đầu tiên: Bộ luật Lao động 2019 (45/2019/QH14), đối chiếu với bản hợp nhất VBHN.
- Tài liệu: [SPEC.md](SPEC.md) (yêu cầu kỹ thuật) · [PLAN.md](PLAN.md) (kế hoạch, §0.1 trạng thái) ·
  **[docs/FINAL_REPORT.md](docs/FINAL_REPORT.md)** (số liệu + sha256 artifact) ·
  [docs/deploy.md](docs/deploy.md).
- Trạng thái: đã qua CP0 → CP3. Có ingest, BM25 + dense/fusion, guard, API, eval, ablation.
  Chưa có reranker; LLM client có nhưng tắt (không cài được Ollama do `sudo` cần mật khẩu);
  Gradio UI mới là scaffold; Docker/CI mới ở mức file.

Mọi con số trong README này copy từ `results/*.json` kèm sha256 (xem `docs/FINAL_REPORT.md` §7).
Số nào chưa sinh ra được từ artifact thì không được viết vào đây.

## Tiến độ

| Phase | Nội dung | Trạng thái |
|---|---|---|
| 0 | Khung repo, `.gitignore`, CI | xong |
| 1 | OCR 2 file scan (83/83 và 86/86 trang) | xong |
| 2 | Config + test harness (137 test toàn bộ `make test`; 125 test nhanh `make check`) | xong |
| 3 | Parse Điều/Khoản/Điểm: gốc 220 Điều, hợp nhất 216 (thiếu 76–79) | xong |
| 4 | Truy xuất BM25 + dense (bge-m3, e5-large) + fusion linear/rrf + OOS | xong |
| 5 | Trả lời trích nguyên văn + guard 3 luật | xong |
| 6 | Tool tính toán + 13 rule có evidence nguyên văn | xong |
| 7 | Bộ đề 200 câu + 30 case, eval (dev/test 50/50) | xong (chưa human review) |
| 8 | Ablation header + ablation retrieval 7 cấu hình | xong (chưa reranker) |
| 9 | API FastAPI (chạy), Docker + CI (file, chưa chạy), Gradio (scaffold) | một phần |
| 10 | Báo cáo final | xong (`docs/FINAL_REPORT.md`) |

### Kết quả chính (copy từ artifact, kèm CI95)

- Trả lời (BM25, coverage 0.85, ngưỡng điểm 1.5):
  dev 100 câu — article 1.00 (56), clause 1.00 (21), fallback 1.00 (10), OOS 1.00 (13), calc 15/15,
  0 vi phạm; test 100 câu — article 1.00 (64), clause 1.00 (19), fallback 1.00 (10), OOS 0.857 (6/7),
  calc 15/15, 1 vi phạm — `results/eval_dev.json`, `results/eval_test.json`.
- Retrieval lá (BM25): dev P@5 0.0874 / nDCG@10 0.2510 [0.1715, 0.3313]; test P@5 0.0731 /
  nDCG@10 0.1926 [0.1294, 0.2588].
- Ablation retrieval: dense một mình **kém hơn** BM25 (dev -8.19pp, CI chênh lệch không chứa 0);
  linear bge-m3 α=0.3 dev +1.33pp (CI chứa 0), test +3.47pp (CI [0.0002, 0.0697]);
  linear e5-large α=0.4 test +5.19pp nhưng CI [-0.0034, 0.1059] → **chưa kết luận có ý nghĩa theo
  nDCG@10**, dù P@5 ×1.88 và MRR ×1.60 so BM25 —
  `results/retrieval_ablation.json`, `results/retrieval_ablation_test.json`.
- Ablation header: `true` nDCG@10 0.2209 vs `none` 0.0038 vs `placebo` 0.0058 —
  `results/header_ablation.json`.
- Ngưỡng OOS: giữ mặc định 1.5 (calibrated) vì bảng ngưỡng↔FPR trên dev không tách được —
  mọi câu trả lời được đều nêu "Điều N" nên không đi qua guard điểm — `results/oos_thresholds.json`.

## Dữ liệu

- PDF luật và mọi dạng text suy ra từ PDF **không được publish** (`.gitignore` chặn `data/raw/*`,
  `data/processed/`, `data/index/`).
- Người dùng tự đặt file vào `data/raw/`; `data/raw/SOURCES.md` (được track) ghi tên file, sha256 và ngày copy.
- Không crawl vbpl.vn.

## Chạy thử

```bash
# 1) môi trường (WSL2, Python 3.11 qua uv)
make setup      # uv sync vào ~/.venvs/vn-rag

# 2) kiểm tra
make check      # ruff + pytest (bỏ qua test cần dữ liệu thật)
make t T=tests/test_smoke.py
```

## Giới hạn đã biết

- Hệ thống không bảo đảm "không ảo giác". Guard chỉ kiểm được: tập `node_id` được trích,
  định dạng trích dẫn, và mọi con số phải có trong nguồn đã truy xuất hoặc trong output tool.
  Trích đúng nguồn nhưng diễn giải sai vẫn có thể xảy ra; đó là lý do có `verify_quotes` và
  `numeric_mismatch` trong báo cáo.
- Golden set do LLM sinh và agent tự curate (`author: llm`, `verified_by: agent`), không phải
  người viết tay; mọi báo cáo phải ghi rõ điều này khi trích số liệu.
- Câu trả lời về mức lương tối thiểu, ngày phép luôn gắn nhãn "mức tối thiểu" và nêu giả định.