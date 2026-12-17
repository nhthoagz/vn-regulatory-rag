"""Đẩy artifact luật lên HF Dataset private và gói demo lên HF Space (Docker).

Nguyên tắc (SPEC §10, rule 4): văn bản luật không nằm trong repo GitHub và không nằm
riêng trong repo Space; nó đi vào Dataset private và Space chỉ tải lúc khởi động bằng
secret HF_TOKEN. Cần token có quyền write (token read hiện tại sẽ nhận 403).

Ví dụ:
    python -m scripts.deploy_space --dry-run
    python -m scripts.deploy_space --static      # trang tổng quan (free)
    python -m scripts.deploy_space --private     # Docker Space (cần HF PRO)
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from scripts.check_leak import violations
from src.common.paths import INDEX_DIR, PROCESSED_DIR, REPO_ROOT, RULES_DIR

SPACE_REPO_DEFAULT = "vn-regulatory-rag"
DATA_REPO_DEFAULT = "vn-regulatory-rag-data"
SPACE_ROOTS = ("src", "config")
SPACE_SINGLE = {
    "space/README.md": "README.md",
    "space/Dockerfile": "Dockerfile",
    "space/bootstrap.py": "bootstrap.py",
}
STATIC_DIR = "space/static"


def _walk(rel_dir: str) -> list[str]:
    base = REPO_ROOT / rel_dir
    files = sorted(
        p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    )
    return [p.relative_to(REPO_ROOT).as_posix() for p in files]


def space_manifest() -> list[tuple[str, str]]:
    """Cặp (nguồn trong repo, đích trong repo Space). Không chứa dữ liệu luật."""
    pairs = [(src, dst) for src, dst in SPACE_SINGLE.items()]
    for root in SPACE_ROOTS:
        for rel in _walk(root):
            pairs.append((rel, rel))
    return pairs


def static_manifest() -> list[tuple[str, str]]:
    """Trang tổng quan tĩnh (HTML + README) — không chứa văn bản luật."""
    base = REPO_ROOT / STATIC_DIR
    return [
        (p.relative_to(REPO_ROOT).as_posix(), p.name)
        for p in sorted(base.iterdir())
        if p.is_file()
    ]


def dataset_manifest() -> list[tuple[str, str]]:
    """Artifact chứa văn bản luật đưa vào Dataset private (cùng đường dẫn tương đối)."""
    files: list[str] = []
    for path in sorted(PROCESSED_DIR.glob("*.jsonl")):
        files.append(path.relative_to(REPO_ROOT).as_posix())
    fallback = INDEX_DIR / "fallback_map.json"
    if fallback.is_file():
        files.append(fallback.relative_to(REPO_ROOT).as_posix())
    for path in sorted(RULES_DIR.glob("*.yaml")):
        files.append(path.relative_to(REPO_ROOT).as_posix())
    return [(rel, rel) for rel in files if (REPO_ROOT / rel).is_file()]


def validate(space: list[tuple[str, str]], dataset: list[tuple[str, str]]) -> None:
    """Chặn gói Space vô tình chứa PDF/text luật/secret; kiểm dataset đủ file cần thiết."""
    bad = violations([src for src, _ in space])
    if bad:
        raise SystemExit(f"Space chứa file bị cấm: {bad}")
    missing = [
        rel
        for rel in ("data/processed/chunks_leaf.jsonl", "data/processed/nodes.jsonl")
        if rel not in {dst for _, dst in dataset}
    ]
    if missing:
        raise SystemExit(f"dataset thiếu artifact: {missing} (chạy make build rules trước)")


def stage(pairs: list[tuple[str, str]], dest: Path) -> int:
    if dest.exists():
        shutil.rmtree(dest)
    count = 0
    for src, dst in pairs:
        target = dest / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / src, target)
        count += 1
    return count


def _token() -> str:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    import os

    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise SystemExit("Thiếu HF_TOKEN trong .env hoặc môi trường")
    return token


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="chỉ in manifest, không gọi mạng")
    parser.add_argument(
        "--private", action="store_true", help="đặt cả dataset và Space ở chế độ private"
    )
    parser.add_argument(
        "--space-repo", default=None, help="<user>/<name>; mặc định <user>/vn-regulatory-rag"
    )
    parser.add_argument(
        "--data-repo", default=None, help="<user>/<name>; mặc định <user>/vn-regulatory-rag-data"
    )
    args = parser.parse_args(argv)

    space = space_manifest()
    static = static_manifest()
    dataset = dataset_manifest()
    validate(space, dataset)
    if args.dry_run:
        print(f"space files ({len(space)}):")
        for _, dst in space:
            print("  ", dst)
        print(f"static files ({len(static)}):")
        for _, dst in static:
            print("  ", dst)
        print(f"dataset files ({len(dataset)}):")
        for _, dst in dataset:
            print("  ", dst)
        return 0

    from huggingface_hub import HfApi

    token = _token()
    api = HfApi(token=token)
    user = api.whoami().get("name")
    if not user:
        raise SystemExit("Không xác định được tài khoản Hugging Face từ token")
    space_repo = args.space_repo or f"{user}/{SPACE_REPO_DEFAULT}"
    data_repo = args.data_repo or f"{user}/{DATA_REPO_DEFAULT}"

    try:
        api.create_repo(repo_id=data_repo, repo_type="dataset", private=True, exist_ok=True)
    except Exception as error:  # pragma: no cover - phụ thuộc quyền token
        raise SystemExit(
            "Token không đủ quyền write để tạo dataset (token read nhận 403). "
            f"Chi tiết: {error}"
        ) from error

    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        data_dir = Path(tmp) / "data"
        stage(dataset, data_dir)
        api.upload_folder(
            folder_path=str(data_dir),
            repo_id=data_repo,
            repo_type="dataset",
            commit_message="chore(data): upload processed law artifacts",
        )
        print(f"dataset: https://huggingface.co/datasets/{data_repo}")

        if args.static:
            api.create_repo(
                repo_id=space_repo, repo_type="space", space_sdk="static", exist_ok=True
            )
            static_dir = Path(tmp) / "static"
            stage(static, static_dir)
            api.upload_folder(
                folder_path=str(static_dir),
                repo_id=space_repo,
                repo_type="space",
                commit_message="feat(space): static project overview",
            )
            print(f"space (static): https://huggingface.co/spaces/{space_repo}")
            return 0

        space_dir = Path(tmp) / "space"
        stage(space, space_dir)
        try:
            api.create_repo(
                repo_id=space_repo,
                repo_type="space",
                space_sdk="docker",
                private=args.private,
                exist_ok=True,
            )
        except Exception as error:  # pragma: no cover - phụ thuộc tài khoản
            raise SystemExit(
                "Không tạo được Docker Space (HF hiện yêu cầu gói PRO cho cpu-basic → 402). "
                "Dùng `--static` cho trang tổng quan miễn phí. "
                f"Chi tiết: {error}"
            ) from error
        api.upload_folder(
            folder_path=str(space_dir),
            repo_id=space_repo,
            repo_type="space",
            commit_message="feat(space): regulatory RAG demo (FastAPI + HTML)",
        )
        api.add_space_secret(repo_id=space_repo, key="HF_TOKEN", value=token)
        api.add_space_variable(repo_id=space_repo, key="DATA_REPO_ID", value=data_repo)
    print(f"space:   https://huggingface.co/spaces/{space_repo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
