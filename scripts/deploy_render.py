"""Tạo (hoặc cập nhật) web service Render miễn phí cho demo vn-regulatory-rag.

Dùng REST API của Render với `RENDER_API_KEY` trong `.env` (quyền tạo service + env var).
Service dùng `Dockerfile.render` (build từ Dockerfile trong repo public, không cần GitHub App),
runtime tải artifact luật từ HF Dataset private bằng secret `HF_TOKEN`.

Ví dụ:
    python -m scripts.deploy_render --dry-run
    python -m scripts.deploy_render            # tạo nếu chưa có, cập nhật nếu đã có
    python -m scripts.deploy_render --status   # chỉ in trạng thái service
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.render.com/v1"
SERVICE_NAME = "vn-regulatory-rag"
REPO_URL = "https://github.com/nthoagz/vn-regulatory-rag"
DATA_REPO_DEFAULT = "ruhua2305/vn-regulatory-rag-data"
BRANCH = "main"
DOCKERFILE = "Dockerfile.render"
HEALTH_PATH = "/health"
SMOKE_QUESTION = "Điều 98 quy định mức lương làm thêm giờ thế nào?"


def _request(
    method: str, path: str, token: str, payload: object = None
) -> tuple[int, object]:
    """Gọi API Render; trả (status, json). Không raise để caller tự quyết định."""
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(API + path, data=data, method=method)
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Accept", "application/json")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode() or "null")
    except urllib.error.HTTPError as error:
        detail = error.read().decode()
        try:
            return error.code, json.loads(detail)
        except json.JSONDecodeError:
            return error.code, {"error": detail}


def load_token() -> str:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    token = os.environ.get("RENDER_API_KEY", "").strip()
    if not token:
        raise SystemExit("Thiếu RENDER_API_KEY trong .env")
    return token


def first_owner(token: str) -> str:
    status, body = _request("GET", "/owners?limit=5", token)
    if status != 200 or not isinstance(body, list) or not body:
        raise SystemExit(f"Không lấy được ownerId (HTTP {status}): {body}")
    return body[0]["owner"]["id"]


def find_service(token: str) -> dict | None:
    status, body = _request("GET", f"/services?name={SERVICE_NAME}&limit=20", token)
    if status != 200 or not isinstance(body, list):
        return None
    for entry in body:
        service = entry.get("service", {})
        if service.get("name") == SERVICE_NAME:
            return service
    return None


def service_payload(owner_id: str) -> dict:
    """Payload tạo web service Docker trên gói free (đúng schema servicePOST)."""
    return {
        "type": "web_service",
        "name": SERVICE_NAME,
        "ownerId": owner_id,
        "repo": REPO_URL,
        "branch": BRANCH,
        "autoDeploy": "yes",
        "serviceDetails": {
            "env": "docker",
            "plan": "free",
            "region": "singapore",
            "healthCheckPath": HEALTH_PATH,
            "envSpecificDetails": {
                "dockerfilePath": f"./{DOCKERFILE}",
                "dockerContext": ".",
            },
        },
    }


def expected_env_vars(data_repo_id: str) -> dict[str, str]:
    """Biến môi trường runtime: HF token để tải dataset private + LLM provider A."""
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    hf_token = os.environ.get("HF_TOKEN", "").strip()
    if not hf_token:
        raise SystemExit("Thiếu HF_TOKEN trong .env (cần để tải dataset private lúc khởi động)")
    
    env_vars = {
        "HF_TOKEN": hf_token,
        "DATA_REPO_ID": data_repo_id,
        "PYTHONUNBUFFERED": "1",
    }
    
    # LLM provider A: OpenRouter + Nemotron (optional, enable if configured).
    llm_base_url = os.environ.get("VN_RAG_LLM_A_BASE_URL", "").strip()
    llm_api_key = os.environ.get("VN_RAG_LLM_A_API_KEY", "").strip()
    llm_model = os.environ.get("VN_RAG_LLM_A_MODEL", "").strip()
    
    if llm_base_url and llm_api_key and llm_model:
        env_vars["VN_RAG_LLM_A_BASE_URL"] = llm_base_url
        env_vars["VN_RAG_LLM_A_API_KEY"] = llm_api_key
        env_vars["VN_RAG_LLM_A_MODEL"] = llm_model
        print("(LLM provider A đã được cấu hình)", file=sys.stderr)
    else:
        print(
            "(LLM provider A chưa cấu hình; hệ thống sẽ chạy extractive-only)",
            file=sys.stderr,
        )
    
    return env_vars


def upsert_env_vars(token: str, service_id: str, env_vars: dict[str, str]) -> tuple[int, object]:
    payload = [{"key": key, "value": value} for key, value in env_vars.items()]
    return _request("PUT", f"/services/{service_id}/env-vars", token, payload)


def trigger_deploy(token: str, service_id: str) -> tuple[int, object]:
    return _request(
        "POST", f"/services/{service_id}/deploys", token, {"clearCache": "do_not_clear"}
    )


def wait_for_live(url: str, timeout_seconds: int = 1200) -> bool:
    """Chờ `/health` trả 200 (free tier ngủ khi rảnh nên lần đầu có thể chậm)."""
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}{HEALTH_PATH}", timeout=20) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(20)
    return False


def smoke_ask(url: str) -> dict:
    body = json.dumps({"question": SMOKE_QUESTION}).encode()
    request = urllib.request.Request(f"{url}/ask", data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="chỉ in payload, không gọi API")
    parser.add_argument("--status", action="store_true", help="chỉ in trạng thái service hiện có")
    parser.add_argument("--data-repo", default=DATA_REPO_DEFAULT)
    parser.add_argument("--no-wait", action="store_true", help="không chờ deploy xong")
    args = parser.parse_args(argv)

    if args.dry_run:
        print(json.dumps(service_payload("<ownerId>"), ensure_ascii=False, indent=2))
        print("env vars:", sorted(expected_env_vars(args.data_repo)))
        return 0

    token = load_token()
    service = find_service(token)
    if args.status:
        if not service:
            print(f"Service {SERVICE_NAME} chưa tồn tại")
            return 1
        print(json.dumps(service, ensure_ascii=False, indent=2))
        return 0

    if service is None:
        owner_id = first_owner(token)
        status, body = _request("POST", "/services", token, service_payload(owner_id))
        if status not in (200, 201) or not isinstance(body, dict):
            raise SystemExit(f"Tạo service thất bại (HTTP {status}): {body}")
        service = body.get("service", body)
        print(f"đã tạo service {service['id']}")
    else:
        details = service.get("serviceDetails") or {}
        print(f"service đã có: {service['id']} ({details.get('url')})")

    service_id = service["id"]
    status, body = upsert_env_vars(token, service_id, expected_env_vars(args.data_repo))
    if status not in (200, 201):
        raise SystemExit(f"Đặt env var thất bại (HTTP {status}): {body}")
    print("đã cập nhật env var")

    status, body = trigger_deploy(token, service_id)
    if status not in (200, 201, 202):
        raise SystemExit(f"Trigger deploy thất bại (HTTP {status}): {body}")

    url = (service.get("serviceDetails") or {}).get("url") or (
        f"https://{SERVICE_NAME}.onrender.com"
    )
    print(f"deploy đang chạy; URL: {url}")
    if args.no_wait:
        return 0

    if not wait_for_live(url):
        raise SystemExit(f"/health không trả 200 trong thời gian chờ: {url}")

    answer = smoke_ask(url)
    print(
        "smoke /ask:",
        json.dumps(
            {
                "refused": answer.get("refused"),
                "node_ids": (answer.get("node_ids") or [])[:3],
                "answer_head": (answer.get("answer") or "")[:180],
            },
            ensure_ascii=False,
        ),
    )
    print(f"LIVE: {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
