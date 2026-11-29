from __future__ import annotations

import httpx
import pytest

from src.core.llm import LLMClient, LLMUnavailable


def test_from_env_is_none_without_configuration(monkeypatch) -> None:
    for role in ("A", "B"):
        for suffix in ("BASE_URL", "API_KEY", "MODEL"):
            monkeypatch.delenv(f"VN_RAG_LLM_{role}_{suffix}", raising=False)
    assert LLMClient.from_env() is None
    assert LLMClient.from_env("B") is None


def test_from_env_reads_generator_and_judge_roles(monkeypatch) -> None:
    monkeypatch.setenv("VN_RAG_LLM_A_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("VN_RAG_LLM_A_API_KEY", "ollama")
    monkeypatch.setenv("VN_RAG_LLM_A_MODEL", "qwen2.5:7b-instruct")
    monkeypatch.setenv("VN_RAG_LLM_B_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setenv("VN_RAG_LLM_B_API_KEY", "sk-test")
    monkeypatch.setenv("VN_RAG_LLM_B_MODEL", "judge-model")

    generator = LLMClient.from_env("A")
    assert generator is not None
    assert generator.model == "qwen2.5:7b-instruct"
    assert generator.base_url == "http://127.0.0.1:11434/v1"
    assert generator.api_key == "ollama"

    judge = LLMClient.from_env("B")
    assert judge is not None
    assert judge.model == "judge-model"
    assert judge.api_key == "sk-test"
    assert judge.model != generator.model


def test_from_env_allows_empty_api_key_for_local(monkeypatch) -> None:
    monkeypatch.setenv("VN_RAG_LLM_A_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.delenv("VN_RAG_LLM_A_API_KEY", raising=False)
    monkeypatch.setenv("VN_RAG_LLM_A_MODEL", "qwen2.5:7b-instruct")
    client = LLMClient.from_env("A")
    assert client is not None
    assert client.api_key == ""
    assert client.available is True


def test_complete_omits_authorization_without_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    client = LLMClient(
        base_url="http://127.0.0.1:11434/v1",
        api_key="",
        model="qwen2.5:7b-instruct",
        transport=httpx.MockTransport(handler),
    )
    assert client.complete("s", "u") == "ok"


def test_complete_raises_when_not_configured() -> None:
    client = LLMClient(base_url="", api_key="", model="")
    assert client.available is False
    with pytest.raises(LLMUnavailable):
        client.complete("system", "user")


def test_complete_parses_chat_completion() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer k"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": 'Trả lời [[X:D98.K1.a]]'}}]},
        )

    client = LLMClient(
        base_url="http://llm.local/v1",
        api_key="k",
        model="test",
        transport=httpx.MockTransport(handler),
    )
    assert client.complete("s", "u") == 'Trả lời [[X:D98.K1.a]]'


def test_complete_maps_http_error_to_unavailable() -> None:
    client = LLMClient(
        base_url="http://llm.local/v1",
        api_key="k",
        model="test",
        transport=httpx.MockTransport(lambda request: httpx.Response(500, json={})),
    )
    with pytest.raises(LLMUnavailable):
        client.complete("s", "u")