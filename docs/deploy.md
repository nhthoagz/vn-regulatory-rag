# Deploy & vận hành

## 1. Chuẩn bị (một lần)

```bash
uv venv ~/.venvs/vn-rag --python 3.11
uv pip install --python ~/.venvs/vn-rag/bin/python -e .
make ocr        # nếu chưa có data/raw/*-ocr.pdf
make build      # nodes.jsonl, chunks_*.jsonl, fallback_map.json, ingest_report.json
make rules      # rules/*.yaml có evidence nguyên văn
make golden && make eval
```

`rules/`, `data/processed/`, `data/index/`, `data/ingest_report.json` **không nằm trong git**
(chứa text luật — rule 4). Trên máy mới phải chạy `make rules && make build` trước khi phục vụ.

## 2. Chạy API

```bash
make serve                      # http://127.0.0.1:8000/docs
curl -s localhost:8000/health
curl -s -X POST localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question":"Điều 98 quy định mức lương làm thêm giờ thế nào?"}'
curl -s -X POST localhost:8000/calc/overtime -H 'content-type: application/json' \
  -d '{"hourly_wage":"50000","hours":"4","kind":"weekday"}'
```

`/ask` nhận `mode` ∈ `bm25|dense|linear|rrf`; `dense/linear/rrf` cần cài extra `ml`
(`uv pip install -e .[ml]`), đã tải model (`python -m scripts.fetch_models`) và có cache dense.
Mode mặc định `bm25` không cần model.

## 3. Docker

```bash
make build && make rules         # artifact phải có trước khi build image
docker build -t vn-rag:0.1 .
docker run --rm -p 8000:8000 vn-rag:0.1
```

## 4. Biến môi trường

| Biến | Ý nghĩa |
|---|---|
| `DENSE_MODEL` | `bge-m3` (mặc định) hoặc `e5-large`, dùng khi `mode != bm25` |
| `EMBED_THREADS` | số thread CPU khi embed (mặc định 4) |
| `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `LLM_MODEL` | bật lớp LLM tuỳ chọn; thiếu thì trả lời extractive |
| `HF_HOME` | cache model (mặc định `~/.cache/huggingface`) |

## 5. Kiểm tra sức khoẻ & bất biến

```bash
make lint && make leak
uv run pytest -m "not realdata"           # nhanh, không cần PDF/model
uv run pytest -m realdata                 # cần PDF đã OCR
python -m scripts.parse_stats             # số ingest + bất biến node_id
python -m scripts.eval --split all  # ngưỡng lấy từ config/thresholds.yaml
```

## 6. Giới hạn đã biết

- Bản hợp nhất thiếu Điều 76–79 (mất trang in 33–34) → trả từ bản gốc kèm cảnh báo bắt buộc.
- Không có dense/reranker/LLM trong CI: CI chỉ chạy test không cần model.
- Docker/CI mới ở mức file, chưa chạy trên hạ tầng thật (docker chưa cài trên máy phát triển).

## 7. Triển khai Hugging Face Space

Artifact luật (`data/processed`, `data/index/fallback_map.json`, `rules`) nằm trong HF Dataset
**private** `ruhua2305/vn-regulatory-rag-data` (đã upload 2026-12-17, 8 file).

- **Đã deploy — Static Space (miễn phí)**: https://ruhua2305-vn-regulatory-rag.static.hf.space/
  Nội dung: trang tổng quan HTML + máy tính lương/phép bằng JS, không chứa văn bản luật.
  Upload lại: `uv run python -m scripts.deploy_space --static` (nguồn `space/static/`).
- **Chưa deploy được — Docker Space**: tài khoản `ruhua2305` không có PRO; gọi tạo Docker Space
  trả `402 Payment Required: hosting Gradio and Docker Spaces on free cpu-basic requires a PRO subscription`.
  Khi có PRO: `uv run python -m scripts.deploy_space --private` (tạo/cập nhật dataset private + Space
  Docker với `bootstrap.py` tải artifact lúc khởi động, secret `HF_TOKEN`, biến `DATA_REPO_ID`).
- Kiểm tra rò rỉ: `space_manifest()` đi qua `scripts.check_leak.violations`; test ở
  `tests/test_deploy_space.py` chặn dữ liệu luật lọt vào gói Space.

## 8. Triển khai Render (miễn phí, đang chạy)

**Đang chạy: https://vn-regulatory-rag.onrender.com/** (Render free web service, Docker runtime).

Lý do chọn Render: Hugging Face từ chối Docker Space trên gói free (`402 Payment Required` —
account `ruhua2305` không có PRO), trong khi Render Free Web Service miễn phí với 750 giờ/tháng,
ngủ sau ~15 phút không có traffic (request đầu tiên ~50 s), 512 MB RAM, build từ Dockerfile
trong repo public không cần GitHub App.

### Kiến trúc triển khai

```
GitHub (public, không có luật)  →  Render Docker build (Dockerfile.render)
                                        ↓ runtime, mỗi lần boot
                              HF Dataset private (data/processed, data/index/fallback_map.json, rules)
                                        ↓ scripts/render_bootstrap.py (snapshot_download)
                              uvicorn src.api.app:app  →  /  /health  /ask  /calc/*
```

- `Dockerfile.render`: chỉ COPY `src`, `config`, `scripts`; `pip install` fastapi/uvicorn/pyyaml/
pydantic/python-dotenv/httpx/huggingface_hub; CMD `python scripts/render_bootstrap.py`.
- `scripts/render_bootstrap.py`: `snapshot_download(allow_patterns=[...])` từ `DATA_REPO_ID`
rồi `exec uvicorn` với `PORT` (10000).
- `scripts/deploy_render.py`: gọi Render API (`/owners`, `/services`, `PUT /services/{id}/env-vars`,
`POST /services/{id}/deploys`), đặt `HF_TOKEN` + `DATA_REPO_ID`, chờ `/health` 200 rồi smoke `/ask`.

### Lệnh

```bash
source scripts/env.sh
make deploy-render            # tạo/cập nhật service + env var + deploy + smoke test
make render-status            # in JSON trạng thái service
uv run python -m scripts.deploy_render --dry-run   # xem payload
```

### Giữ service không ngủ (keepalive)

Render free ngủ sau ~15 phút không có traffic; khi ngủ, mở link có thể gặp `Bad Gateway` trong lúc container
thức dậy. Workflow `.github/workflows/keepalive.yml` ping `GET /health` mỗi 5 phút bằng GitHub Actions
(và có `workflow_dispatch` để ping thủ công). Nếu cần tiết kiệm 750 giờ free instance của workspace,
tắt workflow này trong tab Actions; khi đó mở link lần đầu có thể mất ~50 s hoặc cần `make deploy-render`
để khởi động lại instance.

### Giới hạn của bản free

- Ngủ sau ~15 phút rảnh → request đầu chậm ~50 s (ghi rõ trong README để người xem CV không bất ngờ).
- 512 MB RAM: đủ cho BM25 thuần (không nạp torch/dense). Mode dense/linear cần RAM lớn hơn.
- Secrets chỉ đặt trên Render (`HF_TOKEN`, `DATA_REPO_ID`); `.env` local không commit.
