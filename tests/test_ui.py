"""Trang demo tại `/` phải trả HTML có form hỏi đáp và gọi đúng API cùng origin."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.app import app


def test_root_serves_demo_page() -> None:
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "vn-regulatory-rag" in body
    assert 'fetch(\'/ask\'' in body
    assert "calcOvertime" in body
    assert "Bộ luật Lao động 2019" in body
