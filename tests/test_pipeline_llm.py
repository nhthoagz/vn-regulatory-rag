"""Test LLM integration vào pipeline với mock LLM client."""
from __future__ import annotations

import httpx
import pytest

from src.common.paths import DATA_DIR
from src.core.llm import LLMClient
from src.core.pipeline import Pipeline


class FakeLLMClient(LLMClient):
    """LLM giả: trả câu trả lời có trích dẫn hợp lệ, không gọi API."""

    def __init__(self, response: str, model: str = "fake") -> None:
        super().__init__(
            base_url="http://fake",
            api_key="fake",
            model=model,
            transport=httpx.MockTransport(lambda r: httpx.Response(200)),
        )
        self._response = response

    def complete(self, system: str, user: str, temperature: float = 0.0) -> str:
        """Trả response được cài đặt sẵn."""
        return self._response


@pytest.mark.realdata
def test_pipeline_with_llm_generates_natural_answer() -> None:
    """Pipeline với LLM dùng câu trả lời LLM, không extractive."""
    chunks_path = DATA_DIR / "processed" / "chunks.jsonl"
    nodes_path = DATA_DIR / "processed" / "nodes.jsonl"
    fallback_path = DATA_DIR / "processed" / "fallback_map.json"

    if not chunks_path.exists():
        pytest.skip("chunks.jsonl không tồn tại")

    # LLM trả câu trả lời hợp lệ: có trích dẫn đúng định dạng.
    fake_llm = FakeLLMClient(
        "Mức lương làm thêm giờ được quy định là 150% tiền lương bình thường. "
        "[[18-VBHN-VPQH-2026:D98.K1.a]]"
    )

    pipeline = Pipeline(
        chunks_path=chunks_path,
        nodes_path=nodes_path,
        fallback_path=fallback_path,
        llm=fake_llm,
    )

    answer = pipeline.ask("Điều 98 quy định mức lương làm thêm giờ thế nào?")

    # LLM pass guard → câu trả lời phải là từ LLM.
    assert not answer.refused
    assert not answer.violations
    assert "150%" in answer.answer
    assert "[[18-VBHN-VPQH-2026:D98.K1.a]]" in answer.answer


@pytest.mark.realdata
def test_pipeline_with_llm_fallback_on_guard_violation() -> None:
    """LLM bị guard chặn → fallback extractive."""
    chunks_path = DATA_DIR / "processed" / "chunks.jsonl"
    nodes_path = DATA_DIR / "processed" / "nodes.jsonl"
    fallback_path = DATA_DIR / "processed" / "fallback_map.json"

    if not chunks_path.exists():
        pytest.skip("chunks.jsonl không tồn tại")

    # LLM trả câu trả lời bịa (con số không có trong source).
    fake_llm = FakeLLMClient(
        "Mức lương làm thêm giờ là 200% bình thường. "
        "[[18-VBHN-VPQH-2026:D98.K1.a]]"
    )

    pipeline = Pipeline(
        chunks_path=chunks_path,
        nodes_path=nodes_path,
        fallback_path=fallback_path,
        llm=fake_llm,
    )

    answer = pipeline.ask("Điều 98 quy định mức lương làm thêm giờ thế nào?")

    # Guard fail → fallback extractive.
    # Extractive trả trích dẫn từ first_quote().
    assert not answer.refused
    assert answer.answer  # Có câu trả lời (extractive fallback).
    assert "[[18-VBHN-VPQH-2026:D98" in answer.answer  # Extractive format.


@pytest.mark.realdata
def test_pipeline_without_llm_uses_extractive_only() -> None:
    """Pipeline mà không có LLM thì chỉ dùng extractive."""
    chunks_path = DATA_DIR / "processed" / "chunks.jsonl"
    nodes_path = DATA_DIR / "processed" / "nodes.jsonl"
    fallback_path = DATA_DIR / "processed" / "fallback_map.json"

    if not chunks_path.exists():
        pytest.skip("chunks.jsonl không tồn tại")

    pipeline = Pipeline(
        chunks_path=chunks_path,
        nodes_path=nodes_path,
        fallback_path=fallback_path,
        llm=None,  # Explicit: không có LLM.
    )

    answer = pipeline.ask("Điều 98 quy định mức lương làm thêm giờ thế nào?")

    # Extractive format.
    assert not answer.refused
    assert '"' in answer.answer  # Extractive dùng quote.
    assert "[[18-VBHN-VPQH-2026:D98" in answer.answer
