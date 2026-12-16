# Demo chạy cục bộ

Trang demo là một trang HTML tĩnh do chính FastAPI phục vụ tại `/`, gọi `/ask`, `/calc/overtime`,
`/calc/leave` cùng origin. Không cần token, không cần mạng, không gọi LLM (chế độ extractive).

## 1. Chuẩn bị (nếu chưa có artifact)

```bash
source scripts/env.sh
make build        # data/processed/*, data/index/fallback_map.json (chứa text luật -> không commit)
make rules        # rules/*.yaml (chứa trích dẫn luật -> không commit)
```

## 2. Chạy

```bash
make serve        # http://127.0.0.1:8000/
```

Mở trình duyệt tại `http://127.0.0.1:8000/`:

- Tab **Hỏi đáp pháp luật**: nhập câu hỏi hoặc bấm câu mẫu. Kết quả hiển thị badge trạng thái
  (đã trả lời / từ chối), câu trả lời trích nguyên văn kèm trích dẫn `[Bộ luật Lao động số 45/2019/QH14, Điều …, Khoản …, Điểm …]`,
  danh sách trích dẫn và cảnh báo nếu câu trả lời lấy từ bản gốc thay cho Điều bị thiếu trong bản hợp nhất.
- Tab **Tính lương & phép**: nhập lương giờ, số giờ, loại ngày → kết quả `Decimal` kèm câu trích rule;
  nhập số năm làm việc → số ngày nghỉ hằng năm.

Ghi chú khi quay video CV: các câu nên quay là câu mẫu có sẵn (Điều 98, nghỉ hằng năm, Điều 76),
ưu tiên câu hỏi có nêu số Điều vì bộ đề hiện tại làm tốt nhóm đó (100% `article_lookup`, `clause_lookup`).

## 3. API (cùng máy)

```bash
curl -s http://127.0.0.1:8000/health
curl -s -X POST http://127.0.0.1:8000/ask -H 'content-type: application/json' \
  -d '{"question":"Điều 98 quy định mức lương làm thêm giờ thế nào?"}'
curl -s -X POST http://127.0.0.1:8000/calc/overtime -H 'content-type: application/json' \
  -d '{"hourly_wage":"50000","hours":"4","kind":"weekday"}'
curl -s -X POST http://127.0.0.1:8000/calc/leave -H 'content-type: application/json' \
  -d '{"years_of_service":5}'
```

## 4. Docker

```bash
make build && make rules
docker build -t vn-rag:0.2 .
docker run --rm -p 8000:8000 vn-rag:0.2
```

Image chứa text luật đã xử lý (được copy vào image lúc build, **không** nằm trong git).
Chỉ đẩy image lên registry công khai nếu chấp nhận text luật công khai; mặc định giữ cục bộ.

## 5. Hosting công khai (chưa bật trong repo này)

Repo không kèm token HF. Muốn có URL công khai mà vẫn không đưa text luật lên repo public:

1. Tạo Hugging Face **Dataset private** chứa `data/processed/`, `data/index/`, `rules/` (sinh bằng `make build rules`).
2. Tạo Space Docker (CPU basic) từ repo này; thêm secret `HF_TOKEN` (read) và bước khởi động tải dataset về `/app/data`.
3. Thêm `GRADIO_SERVER_NAME=0.0.0.0` nếu dùng `src/ui/gradio_app.py`.

Vì chưa có token HF trong môi trường hiện tại, phần này chưa được chạy thật — không ghi "đã deploy".
