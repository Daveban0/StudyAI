"""Тесты аутентификации: регистрация, вход, JWT-куки, CSRF, ротация, пароль."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.security import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    create_token,
    decode_token,
    hash_password,
    validate_password_policy,
    verify_password,
)

REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
LOGOUT_URL = "/api/v1/auth/logout"
ME_URL = "/api/v1/auth/me"
PASSWORD_URL = "/api/v1/auth/password"
CSRF_URL = "/api/v1/auth/csrf"


def csrf_headers(client: TestClient) -> dict[str, str]:
    """Получает CSRF-токен (кука выдаётся на любой GET) и заголовок для POST."""
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token, "CSRF-кука не выдана"
    return {"X-CSRF-Token": token}


def register(client: TestClient, **overrides) -> dict:
    payload = {
        "email": "student@example.com",
        "name": "Анна",
        "password": "Parol123",
        **overrides,
    }
    return client.post(
        REGISTER_URL, json=payload, headers=csrf_headers(client)
    )


# ===================== Регистрация =====================
def test_register_success_sets_httponly_cookies(client: TestClient) -> None:
    r = register(client)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["user"]["email"] == "student@example.com"
    assert data["user"]["role"] == "user"
    assert "password" not in r.text and "password_hash" not in r.text

    set_cookies = [v for k, v in r.headers.items() if k.lower() == "set-cookie"]
    access_cookie = next(c for c in set_cookies if c.startswith(f"{ACCESS_COOKIE}="))
    assert "HttpOnly" in access_cookie
    assert ACCESS_COOKIE in client.cookies
    assert REFRESH_COOKIE in client.cookies


def test_register_duplicate_email_409(client: TestClient) -> None:
    assert register(client).status_code == 201
    r = register(client, name="Другой")
    assert r.status_code == 409
    assert "уже существует" in r.json()["detail"]


def test_register_weak_password_422(client: TestClient) -> None:
    r = register(client, password="слабый")
    assert r.status_code == 422
    assert "минимум 8 символов" in r.json()["detail"]


def test_register_requires_csrf(client: TestClient) -> None:
    r = client.post(
        REGISTER_URL,
        json={"email": "x@y.ru", "name": "X", "password": "Parol123"},
    )
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_failed"


def test_register_rate_limit(fake_redis, client: TestClient) -> None:
    for i in range(10):
        r = register(client, email=f"user{i}@example.com")
        assert r.status_code == 201, r.text
    r = register(client, email="user10@example.com")
    assert r.status_code == 429
    assert "подождите" in r.json()["detail"].lower()


# ===================== Вход =====================
def test_login_success_and_me(client: TestClient) -> None:
    register(client)
    client.cookies.clear()

    r = client.post(
        LOGIN_URL,
        json={"email": "student@example.com", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    assert r.json()["user"]["name"] == "Анна"

    me = client.get(ME_URL)
    assert me.status_code == 200
    assert me.json()["email"] == "student@example.com"


def test_login_wrong_password_401(client: TestClient) -> None:
    register(client)
    client.cookies.clear()
    r = client.post(
        LOGIN_URL,
        json={"email": "student@example.com", "password": "Wrong123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 401
    assert "Неверный email или пароль" in r.json()["detail"]


def test_login_unknown_email_same_message(client: TestClient) -> None:
    r = client.post(
        LOGIN_URL,
        json={"email": "ghost@example.com", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 401
    assert "Неверный email или пароль" in r.json()["detail"]


def test_me_requires_auth(client: TestClient) -> None:
    r = client.get(ME_URL)
    assert r.status_code == 401


async def test_blocked_user_cannot_login(client: TestClient, db) -> None:
    from app.database.repositories import UserRepository

    register(client)
    client.cookies.clear()

    repo = UserRepository(db)
    user = await repo.get_by_email("student@example.com")
    assert user is not None
    await repo.set_blocked(user.id, True)
    await db.commit()  # TestClient работает в другом соединении — нужен commit

    r = client.post(
        LOGIN_URL,
        json={"email": "student@example.com", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 403
    assert "заблокирован" in r.json()["detail"]


# ===================== Refresh / Logout =====================
def test_refresh_rotates_tokens(client: TestClient) -> None:
    register(client)
    old_refresh = client.cookies.get(REFRESH_COOKIE)
    assert old_refresh

    r = client.post(REFRESH_URL, headers=csrf_headers(client))
    assert r.status_code == 200, r.text
    new_refresh = client.cookies.get(REFRESH_COOKIE)
    assert new_refresh and new_refresh != old_refresh

    # Старый refresh отозван — повторное использование отклоняется
    # (сначала убираем ротированную куку, иначе клиент пришлёт именно её)
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE, old_refresh, path="/api")
    r2 = client.post(REFRESH_URL, headers=csrf_headers(client))
    assert r2.status_code == 401


def test_logout_revokes_session(client: TestClient) -> None:
    register(client)
    r = client.post(LOGOUT_URL, headers=csrf_headers(client))
    assert r.status_code == 200

    # После выхода /me недоступен
    assert client.get(ME_URL).status_code == 401
    # И повторный refresh тоже
    r2 = client.post(REFRESH_URL, headers=csrf_headers(client))
    assert r2.status_code == 401


# ===================== Смена пароля =====================
def test_change_password(client: TestClient) -> None:
    register(client)
    r = client.post(
        PASSWORD_URL,
        json={"current_password": "Parol123", "new_password": "Novyj456"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text

    client.cookies.clear()
    # Старый пароль больше не работает
    r_old = client.post(
        LOGIN_URL,
        json={"email": "student@example.com", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r_old.status_code == 401
    # Новый работает
    r_new = client.post(
        LOGIN_URL,
        json={"email": "student@example.com", "password": "Novyj456"},
        headers=csrf_headers(client),
    )
    assert r_new.status_code == 200


def test_change_password_wrong_current(client: TestClient) -> None:
    register(client)
    r = client.post(
        PASSWORD_URL,
        json={"current_password": "NetTakogo1", "new_password": "Novyj456"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 422
    assert "текущий пароль" in r.json()["detail"].lower()


# ===================== Юнит: security =====================
def test_password_hash_roundtrip() -> None:
    h = hash_password("Secure123")
    assert h != "Secure123"
    assert verify_password(h, "Secure123")
    assert not verify_password(h, "secure123")
    assert not verify_password("not-a-hash", "x")


@pytest.mark.parametrize(
    "pw,ok",
    [
        ("Parol123", True),
        ("short1A", False),      # < 8
        ("alllowercase1", False),  # нет заглавной
        ("ALLUPPERCASE1", False),  # нет строчной
        ("NoDigitsHere", False),   # нет цифры
    ],
)
def test_password_policy(pw: str, ok: bool) -> None:
    assert (validate_password_policy(pw) is None) is ok


def test_jwt_kind_and_tamper() -> None:
    access = create_token(1, "user", "access")
    assert decode_token(access, "access") is not None
    # refresh-токен нельзя использовать как access
    refresh = create_token(1, "user", "refresh")
    assert decode_token(refresh, "access") is None
    # подделанный токен отклоняется
    assert decode_token(access + "x", "access") is None
    # истёкший токен отклоняется
    from datetime import timedelta

    expired = create_token(1, "user", "access", expires_delta=timedelta(minutes=-5))
    assert decode_token(expired, "access") is None


# ================= Резервный режим без cookie (bearer) =================
BEARER = {"X-Auth-Mode": "bearer"}


def test_bearer_register_returns_tokens_without_csrf(client: TestClient) -> None:
    """iframe-превью: cookie недоступны — регистрация по заголовку вместо CSRF."""
    r = client.post(
        REGISTER_URL,
        json={"email": "bearer@example.com", "name": "Без Куки", "password": "Parol123"},
        headers=BEARER,
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == "bearer@example.com"


def test_bearer_me_with_authorization_header(client: TestClient) -> None:
    """/auth/me работает по заголовку Authorization, без cookie."""
    token = client.post(
        REGISTER_URL,
        json={"email": "bearer2@example.com", "name": "Без Куки", "password": "Parol123"},
        headers=BEARER,
    ).json()["access_token"]
    client.cookies.clear()

    r = client.get(ME_URL, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "bearer2@example.com"

    # Испорченный токен — 401
    bad = client.get(ME_URL, headers={"Authorization": "Bearer not-a-jwt"})
    assert bad.status_code == 401


def test_bearer_flow_protected_endpoint_and_refresh(client: TestClient) -> None:
    """Полный цикл без cookie: регистрация → защищённый запрос → refresh."""
    data = client.post(
        REGISTER_URL,
        json={"email": "bearer3@example.com", "name": "Без Куки", "password": "Parol123"},
        headers=BEARER,
    ).json()
    client.cookies.clear()
    auth = {"Authorization": f"Bearer {data['access_token']}"}

    created = client.post(
        "/api/v1/goals",
        json={"title": "Цель без cookie", "target_value": 3},
        headers={**auth, **BEARER},
    )
    assert created.status_code == 201, created.text

    refreshed = client.post(
        REFRESH_URL,
        json={"refresh_token": data["refresh_token"]},
        headers=BEARER,
    )
    assert refreshed.status_code == 200, refreshed.text
    new_access = refreshed.json()["access_token"]
    assert new_access and new_access != data["access_token"]

    # Старый refresh отозван ротацией (проверяем без cookie — только тело)
    client.cookies.clear()
    again = client.post(
        REFRESH_URL,
        json={"refresh_token": data["refresh_token"]},
        headers=BEARER,
    )
    assert again.status_code == 401


def test_csrf_still_required_without_bearer_header(client: TestClient) -> None:
    """Обычный режим не ослаблен: без X-Auth-Mode и CSRF-токена — 403."""
    r = client.post(
        REGISTER_URL,
        json={"email": "csrf@example.com", "name": "CSRF", "password": "Parol123"},
    )
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_failed"


def test_cookie_client_gets_both_cookies_and_tokens(client: TestClient) -> None:
    """Обычный клиент получает HttpOnly-куки И токены в теле (страховка)."""
    r = client.post(
        REGISTER_URL,
        json={"email": "cookie@example.com", "name": "Куки", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    assert r.cookies.get(ACCESS_COOKIE)
    assert r.cookies.get(REFRESH_COOKIE)
    assert r.json()["access_token"]
    assert r.json()["token_type"] == "bearer"


def test_session_survives_with_only_refresh_cookie(client: TestClient) -> None:
    """Браузер в iframe может не сохранить access-куку — сессия держится
    на refresh-куке (DB-backed, HttpOnly, path=/api)."""
    register(client)
    # эмулируем потерю короткоживущей access-куки
    client.cookies.delete(ACCESS_COOKIE)

    r = client.get(ME_URL)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "student@example.com"

    # небезопасный метод по-прежнему требует CSRF
    assert client.post("/api/v1/goals", json={"title": "без csrf"}).status_code == 403
    created = client.post(
        "/api/v1/goals",
        json={"title": "Цель", "target_value": 1},
        headers=csrf_headers(client),
    )
    assert created.status_code == 201, created.text


def test_refresh_cookie_session_ends_after_logout(client: TestClient) -> None:
    """После выхода refresh-токен отозван в БД — сессия не восстанавливается."""
    register(client)
    assert client.post(LOGOUT_URL, headers=csrf_headers(client)).status_code == 200
    client.cookies.delete(ACCESS_COOKIE)
    assert client.get(ME_URL).status_code == 401
