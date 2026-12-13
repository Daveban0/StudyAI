"""Тесты API загрузки заданий: валидация, vision-статус, SSE-решение."""
from __future__ import annotations

import io
from typing import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.security import CSRF_COOKIE
from app.services.ai.base import AIChatResult, BaseAIProvider

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
SOLVE_URL = "/api/v1/uploads/solve"
VISION_STATUS_URL = "/api/v1/uploads/vision-status"


def csrf_headers(client: TestClient) -> dict[str, str]:
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient) -> None:
    r = client.post(
        REGISTER_URL,
        json={"email": "solve@example.com", "name": "Решатель", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text


def make_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (200, 120), color=(30, 90, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class FakeSolveProvider(BaseAIProvider):
    async def chat(self, messages, *, model, temperature=0.7, max_tokens=2048,
                   images=None) -> AIChatResult:  # type: ignore[override]
        return AIChatResult(content="ok", model=model)

    async def stream(self, messages, *, model, temperature=0.7, max_tokens=2048,
                     images=None) -> AsyncIterator[str]:  # type: ignore[override]
        # Изображение реально передано провайдеру (vision)
        if images:
            yield "Предмет: математика\n\n"
        yield "Решение по шагам…\n\n"
        yield "Итог: 4"

    async def aclose(self) -> None:
        pass


@pytest.fixture()
def fake_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.ai.factory as factory_module

    monkeypatch.setattr(
        factory_module,
        "create_provider",
        lambda cfg: FakeSolveProvider(api_key="x"),
    )


# ===================== Vision-статус =====================
def test_vision_status_reports_configuration(client: TestClient) -> None:
    make_user(client)
    r = client.get(VISION_STATUS_URL)
    assert r.status_code == 200
    data = r.json()
    # В тестах AI_VISION_MODEL не задан → vision не настроен
    assert data["configured"] is False
    assert "не настроен" in data["message"]
    assert "API" not in str(data).upper() or "ключ" in str(data).lower()


# ===================== Валидация файлов =====================
def test_rejects_unsupported_extension(client: TestClient, fake_ai: None) -> None:
    make_user(client)
    r = client.post(
        SOLVE_URL,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        data={},
        headers=csrf_headers(client),
    )
    assert r.status_code == 415
    assert "не поддерживается" in r.json()["detail"]


def test_rejects_fake_image_extension(client: TestClient, fake_ai: None) -> None:
    make_user(client)
    r = client.post(
        SOLVE_URL,
        files={"file": ("task.jpg", b"not an image at all", "image/jpeg")},
        data={},
        headers=csrf_headers(client),
    )
    assert r.status_code == 415


def test_rejects_oversize_file(client: TestClient, fake_ai: None, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "UPLOAD_MAX_BYTES", 1024)
    make_user(client)
    big = make_jpeg_bytes()
    if len(big) <= 1024:
        big = big + b"\x00" * 2048  # гарантированно больше лимита
    r = client.post(
        SOLVE_URL,
        files={"file": ("big.jpg", big, "image/jpeg")},
        data={},
        headers=csrf_headers(client),
    )
    assert r.status_code == 413


# ===================== Решение =====================
def test_solve_with_image_streams_solution(
    client: TestClient, fake_ai: None, monkeypatch
) -> None:
    from app.core.config import settings

    # Настраиваем vision-модель для этого теста
    monkeypatch.setattr(settings, "AI_VISION_MODEL", "vision-test-model")
    make_user(client)
    r = client.post(
        SOLVE_URL,
        files={"file": ("task.jpg", make_jpeg_bytes(), "image/jpeg")},
        data={"subject": "математика"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    assert "text/event-stream" in r.headers["content-type"]
    assert '"type": "delta"' in r.text
    assert "Решение по шагам" in r.text
    assert '"type": "done"' in r.text


def test_solve_image_without_vision_model_returns_503(
    client: TestClient, fake_ai: None, monkeypatch
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "AI_VISION_MODEL", "")
    monkeypatch.setattr(settings, "AI_VISION_API_KEY", None)
    make_user(client)
    r = client.post(
        SOLVE_URL,
        files={"file": ("task.jpg", make_jpeg_bytes(), "image/jpeg")},
        data={},
        headers=csrf_headers(client),
    )
    assert r.status_code == 503
    assert "vision" in r.json()["detail"].lower() or "фото" in r.json()["detail"].lower()


def test_solve_with_pdf_uses_text_model(
    client: TestClient, fake_ai: None
) -> None:
    import io as _io

    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = _io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(72, 720, "Реши уравнение 2x + 6 = 14")
    c.save()

    make_user(client)
    r = client.post(
        SOLVE_URL,
        files={"file": ("task.pdf", buf.getvalue(), "application/pdf")},
        data={},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    assert '"type": "done"' in r.text


def test_solve_requires_auth(client: TestClient) -> None:
    r = client.post(
        SOLVE_URL,
        files={"file": ("task.jpg", make_jpeg_bytes(), "image/jpeg")},
        data={},
        headers=csrf_headers(client),
    )
    assert r.status_code == 401
