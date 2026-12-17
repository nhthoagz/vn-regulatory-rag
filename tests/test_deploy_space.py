"""Manifest triển khai Space: gói Space không chứa dữ liệu luật, dataset đủ artifact."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_leak import violations
from scripts.deploy_space import (
    dataset_manifest,
    space_manifest,
    stage,
    static_manifest,
    validate,
)
from src.common.paths import PROCESSED_DIR


def test_space_manifest_has_code_and_no_law_data() -> None:
    space = space_manifest()
    dests = {dst for _, dst in space}
    assert {"README.md", "Dockerfile", "bootstrap.py"} <= dests
    assert "src/api/app.py" in dests
    assert "src/ui/index.html" in dests
    assert "config/thresholds.yaml" in dests
    assert not any(
        d.startswith(("data/", "rules/")) or d.endswith((".pdf", ".env")) for d in dests
    )
    assert violations(list(dests)) == []


def test_dataset_manifest_contains_required_artifacts() -> None:
    if not (PROCESSED_DIR / "nodes.jsonl").is_file():
        pytest.skip("chưa có data/processed; chạy make build rules trước")
    dataset = dataset_manifest()
    dests = {dst for _, dst in dataset}
    assert "data/processed/nodes.jsonl" in dests
    assert "data/processed/chunks_leaf.jsonl" in dests
    assert "data/index/fallback_map.json" in dests
    assert any(d.startswith("rules/") and d.endswith(".yaml") for d in dests)
    validate(space_manifest(), dataset)


def test_stage_copies_files_to_destination(tmp_path: Path) -> None:
    count = stage([("space/README.md", "README.md")], tmp_path)
    assert count == 1
    assert (tmp_path / "README.md").is_file()


def test_static_manifest_has_overview_page_only() -> None:
    static = static_manifest()
    dests = {dst for _, dst in static}
    assert {"index.html", "README.md"} <= dests
    assert violations(list(dests)) == []
