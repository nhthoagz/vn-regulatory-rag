---
title: VN Regulatory RAG
emoji: ⚖️
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 8000
pinned: false
---

# VN Regulatory RAG (Bộ luật Lao động 2019)

Demo hỏi đáp pháp luật có trích dẫn kiểm chứng + tính lương làm thêm / nghỉ hằng năm.
Dữ liệu văn bản luật KHÔNG nằm trong repo này: khi khởi động, container tải artifact
(`data/processed`, `data/index/fallback_map.json`, `rules`) từ một Hugging Face Dataset
private được chỉ định bởi biến môi trường `DATA_REPO_ID` (dùng secret `HF_TOKEN`).

Chạy local: xem `docs/demo.md` ở repo gốc.
