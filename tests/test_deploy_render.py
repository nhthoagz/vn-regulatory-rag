"""Test gói deploy Render: payload đúng schema, bootstrap fail sớm, không có gì bị rò rỉ."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts import deploy_render, render_bootstrap


def test_service_payload_targets_free_docker_plan() -> None:
    payload = deploy_render.service_payload("tea-123")
    assert payload["type"] == "web_service"
    assert payload["ownerId"] == "tea-123"
    assert payload["repo"] == "https://github.com/nthoagz/vn-regulatory-rag"
    details = payload["serviceDetails"]
    assert details["env"] == "docker"
    assert details["plan"] == "free"
    assert details["envSpecificDetails"]["dockerfilePath"] == "./Dockerfile.render"


def test_service_payload_is_json_serialisable() -> None:
    assert json.loads(json.dumps(deploy_render.service_payload("tea-123")))["name"] == (
        "vn-regulatory-rag"
    )


def test_env_vars_include_hf_token_and_data_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HF_TOKEN", "hf_dummy")
    env = deploy_render.expected_env_vars("user/data")
    assert env["HF_TOKEN"] == "hf_dummy"
    assert env["DATA_REPO_ID"] == "user/data"


def test_render_dockerfile_never_copies_law_data_and_uses_bootstrap() -> None:
    text = (Path(__file__).resolve().parents[1] / "Dockerfile.render").read_text(encoding="utf-8")
    assert "scripts/render_bootstrap.py" in text
    assert ".pdf" not in text
    assert "HF_TOKEN" in text
    copy_lines = [line.strip() for line in text.splitlines() if line.strip().startswith("COPY")]
    # fallback_map.json là config (không chứa text luật), được phép COPY
    disallowed = [
        line for line in copy_lines
        if ("data/" in line or "rules/" in line) and "fallback_map.json" not in line
    ]
    assert not disallowed, f"COPY line chứa dữ liệu luật: {disallowed}"


def test_bootstrap_required_files_are_the_serving_artifacts() -> None:
    required = set(render_bootstrap.REQUIRED_FILES)
    assert "data/processed/nodes.jsonl" in required
    assert "data/processed/chunks_leaf.jsonl" in required
    assert "data/index/fallback_map.json" in required
    assert any(path.startswith("rules/") for path in required)


def test_bootstrap_reports_missing_files(tmp_path: Path) -> None:
    missing = render_bootstrap.check_required(str(tmp_path))
    assert set(missing) == set(render_bootstrap.REQUIRED_FILES)
    target = tmp_path / "data" / "processed"
    target.mkdir(parents=True)
    (target / "nodes.jsonl").write_text("{}\n", encoding="utf-8")
    assert "data/processed/nodes.jsonl" not in render_bootstrap.check_required(str(tmp_path))


def test_bootstrap_uses_render_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PORT", "10000")
    assert render_bootstrap.uvicorn_command("10000")[-1] == "10000"
    assert render_bootstrap.uvicorn_command("10000")[1] == "src.api.app:app"


def test_no_secret_literals_in_deploy_scripts() -> None:
    root = Path(__file__).resolve().parents[1]
    for name in ("scripts/deploy_render.py", "scripts/render_bootstrap.py", "Dockerfile.render"):
        text = (root / name).read_text(encoding="utf-8")
        assert "rnd_" not in text, name
        assert not re.search(r"hf_[A-Za-z0-9]{20,}", text), name


def test_keepalive_workflow_pings_public_health_endpoint() -> None:
    path = Path(__file__).resolve().parents[1] / ".github/workflows/keepalive.yml"
    text = path.read_text(encoding="utf-8")
    assert "*/5 * * * *" in text
    assert "vn-regulatory-rag.onrender.com/health" in text
    assert "workflow_dispatch" in text
