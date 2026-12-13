"""Тесты healthcheck-эндпоинта."""
from __future__ import annotations

from fastapi.testclient import TestClient

FAKE_KEY = "sk-test-FAKEKEY-should-never-leak-123456"


def test_root_endpoint(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "Study AI"
    assert data["health"] == "/api/v1/health"


def test_health_structure(client: TestClient) -> None:
    """В тестовой среде БД/Redis недоступны → 503 degraded, но структура корректна."""
    r = client.get("/api/v1/health")
    assert r.status_code in (200, 503)
    data = r.json()
    assert data["status"] in ("ok", "degraded")
    assert data["app"] == "Study AI"
    assert data["database"] in ("ok", "error")
    assert data["redis"] in ("ok", "error")
    ai = data["ai"]
    assert ai["provider"] == "openai_compatible"
    assert isinstance(ai["chat_model_configured"], bool)
    assert isinstance(ai["vision_model_configured"], bool)


def test_health_never_leaks_secrets(client: TestClient) -> None:
    """API-ключ и прочие секреты не должны попадать в ответ health."""
    r = client.get("/api/v1/health")
    body = r.text
    assert FAKE_KEY not in body
    assert "test-jwt-secret" not in body
    # ключ не «маскируется» частично — он просто отсутствует
    assert "sk-test" not in body


def test_security_headers_present(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("X-Request-ID")


def test_unknown_api_route_returns_404_json(client: TestClient) -> None:
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert "detail" in r.json()
