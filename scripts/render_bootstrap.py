"""Khởi động demo trên Render: tải artifact luật từ HF Dataset private rồi chạy API.

Văn bản luật không nằm trong repo GitHub (rule 4). Container Render clone repo này rồi
tải `data/processed`, `data/index/fallback_map.json`, `rules/*.yaml` từ dataset private về
filesystem của container (không ghi gì ra git).

Biến môi trường trên Render:
- `HF_TOKEN` (secret): quyền read dataset private.
- `DATA_REPO_ID`: mặc định `ruhua2305/vn-regulatory-rag-data`.
- `PORT`: Render truyền vào (mặc định 10000).

Ai chạy local có data sẵn thì chỉ cần `make serve`; script này dùng cho Render/Docker.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

DATA_REPO_DEFAULT = "ruhua2305/vn-regulatory-rag-data"
ARTIFACT_PATTERNS = [
    "data/processed/*.jsonl",
    "rules/*.yaml",
    # fallback_map.json được COPY vào image, không cần tải
]
REQUIRED_FILES = [
    "data/processed/chunks_leaf.jsonl",
    "data/processed/nodes.jsonl",
    "data/index/fallback_map.json",  # Giờ được embed vào image
    "rules/overtime.yaml",
]


def download_artifacts(dest: str, repo_id: str, token: str | None) -> None:
    """Kéo artifact cần thiết từ HF Dataset; không cần numpy/model weights."""
    from huggingface_hub import snapshot_download

    snapshot_download(
        repo_id=repo_id,
        repo_type="dataset",
        local_dir=dest,
        token=token,
        allow_patterns=ARTIFACT_PATTERNS,
    )


def check_required(dest: str) -> list[str]:
    """Trả danh sách file còn thiếu sau khi tải (để fail sớm với thông báo rõ)."""
    root = Path(dest)
    return [rel for rel in REQUIRED_FILES if not (root / rel).is_file()]


def uvicorn_command(port: str) -> list[str]:
    return ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", port]


def main() -> int:
    repo_id = os.environ.get("DATA_REPO_ID", DATA_REPO_DEFAULT).strip() or DATA_REPO_DEFAULT
    token = os.environ.get("HF_TOKEN") or None
    root = os.environ.get("APP_ROOT", "/app")
    if not os.environ.get("SKIP_DOWNLOAD"):
        download_artifacts(root, repo_id, token)
        missing = check_required(root)
        if missing:
            print(f"Thiếu artifact sau khi tải: {missing}", file=sys.stderr)
            return 1
    os.chdir(root)
    os.execvp("uvicorn", uvicorn_command(os.environ.get("PORT", "10000")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
