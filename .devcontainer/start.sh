#!/usr/bin/env bash
# ============================================================================
# Study AI — запуск полного стека в GitHub Codespaces одной командой.
# Создаёт .env со случайными секретами (если его ещё нет), собирает и
# поднимает docker-compose, ждёт готовности API и печатает адрес сайта.
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

echo "▶ Подготовка окружения…"
if [ ! -f .env ]; then
  # Пишем чистый .env сами (без inline-комментариев из примера), чтобы значения
  # гарантированно парсились docker compose одинаково на любой машине.
  python3 - <<'PY_ENV'
import base64
import os
import pathlib
import secrets

path = pathlib.Path(".env")
secrets_map = {
    "POSTGRES_USER": "studyai",
    "POSTGRES_PASSWORD": secrets.token_urlsafe(18),
    "POSTGRES_DB": "studyai",
    "POSTGRES_HOST": "postgres",
    "POSTGRES_PORT": "5432",
    "JWT_SECRET": secrets.token_hex(32),
    "ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
    "AI_PROVIDER": "openai_compatible",
    "AI_API_KEY": os.environ.get("AI_API_KEY", ""),
    "AI_BASE_URL": os.environ.get("AI_BASE_URL", ""),
    "AI_CHAT_MODEL": os.environ.get("AI_CHAT_MODEL", ""),
}
lines = [
    "ENVIRONMENT=development",
    "LOG_LEVEL=INFO",
    "WEB_PORT=8080",
    *[f"{k}={v}" for k, v in secrets_map.items()],
    "REDIS_URL=redis://redis:6379/0",
    "ACCESS_TOKEN_EXPIRE_MINUTES=720",
    "REFRESH_TOKEN_EXPIRE_DAYS=14",
    "COOKIE_SECURE=false",
    "COOKIE_SAMESITE=lax",
    "INITIAL_ADMIN_EMAIL=admin@example.com",
    "INITIAL_ADMIN_PASSWORD=StudyAdmin123",
]
path.write_text("\n".join(lines) + "\n")
print("  .env создан со случайными секретами")
PY_ENV
else
  echo "  .env уже существует — оставляю как есть"
fi

echo "▶ Сборка и запуск контейнеров (первый раз 3–6 минут)…"
docker compose up -d --build

echo "▶ Ожидание готовности API…"
health_ok=0
for _ in $(seq 1 120); do
  if curl -fsS http://localhost:8080/api/v1/health >/dev/null 2>&1; then
    health_ok=1
    echo "  API отвечает"
    break
  fi
  sleep 2
done

docker compose ps

if [ "$health_ok" -ne 1 ]; then
  echo
  echo "✖ API не поднялся за 4 минуты. Вот что пишет backend:"
  echo "--------------------------------------------------------------------"
  docker compose logs backend --tail=40 || true
  echo "--------------------------------------------------------------------"
  echo "Пришлите эти строки — по ним видно точную причину."
  exit 1
fi
cat <<'TXT'

============================================================================
Готово. Откройте вкладку «Ports» (внизу) → порт 8080 → «Open in Browser».
Это и есть обычный сайт в отдельной вкладке (cookie работают как везде).

Вход администратора:  admin@example.com / StudyAdmin123
Логи:                 docker compose logs -f backend
Остановка:            docker compose down
============================================================================
TXT
