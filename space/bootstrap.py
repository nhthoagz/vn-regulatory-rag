"""Tải artifact luật từ HF Dataset private (secret HF_TOKEN) rồi chạy API.

Artifact không được đưa vào repo/space public; chúng nằm ở dataset private và chỉ được
kéo về filesystem của container lúc khởi động (SPEC §10, rule 4).
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    repo_id = os.environ.get("DATA_REPO_ID", "").strip()
    if not repo_id:
        print("DATA_REPO_ID chưa được đặt (Space variable)", file=sys.stderr)
        return 1
    from huggingface_hub import snapshot_download

    snapshot_download(
        repo_id=repo_id,
        repo_type="dataset",
        local_dir="/app",
        token=os.environ.get("HF_TOKEN"),
        allow_patterns=[
            "data/processed/*.jsonl",
            "data/index/fallback_map.json",
            "rules/*.yaml",
        ],
    )
    os.execvp(
        "uvicorn",
        ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
