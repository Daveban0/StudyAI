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
  cp .env.example .env
  python3 - <<'PY'
import base64
import pathlib
import secrets
import re

path = pathlib.Path(".env")
text = path.read_text()

def set_var(name: str, value: str) -> None:
    global text
    text = re.sub(rf"^{name}=.*$", f"{name}={value}", text, count=1, flags=re.M)

set_var("POSTGRES_PASSWORD", secrets.token_urlsafe(18))
set_var("JWT_SECRET", secrets.token_hex(32))
set_var("ENCRYPTION_KEY", base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
set_var("INITIAL_ADMIN_EMAIL", "admin@example.com")
set_var("INITIAL_ADMIN_PASSWORD", "StudyAdmin123")
path.write_text(text)
print("  .env создан со случайными секретами")
PY
else
  echo "  .env уже существует — оставляю как есть"
fi

# ИИ-ключ можно положить в Codespaces Secrets (Settings → Secrets → AI_API_KEY),
# тогда он подхватится автоматически.
if [ -n "${AI_API_KEY:-}" ] && grep -q '^AI_API_KEY=$' .env; then
  python3 - "$AI_API_KEY" <<'PY'
import pathlib, re, sys
key = sys.argv[1]
p = pathlib.Path(".env")
t = p.read_text()
t = re.sub(r"^AI_API_KEY=.*$", f"AI_API_KEY={key}", t, count=1, flags=re.M)
if re.search(r"^AI_BASE_URL=$", t, flags=re.M):
    t = re.sub(r"^AI_BASE_URL=.*$", "AI_BASE_URL=https://openrouter.ai/api/v1", t, count=1, flags=re.M)
if re.search(r"^AI_CHAT_MODEL=$", t, flags=re.M):
    t = re.sub(r"^AI_CHAT_MODEL=.*$", "AI_CHAT_MODEL=openai/gpt-4o-mini", t, count=1, flags=re.M)
p.write_text(t)
print("  AI_API_KEY из секрета Codespaces добавлен в .env")
PY
fi

echo "▶ Сборка и запуск контейнеров (первый раз 3–6 минут)…"
docker compose up -d --build

echo "▶ Ожидание готовности API…"
for _ in $(seq 1 90); do
  if curl -fsS http://localhost:8080/api/v1/health >/dev/null 2>&1; then
    echo "  API отвечает"
    break
  fi
  sleep 2
done

docker compose ps
cat <<'TXT'

============================================================================
Готово. Откройте вкладку «Ports» (внизу) → порт 8080 → «Open in Browser».
Это и есть обычный сайт в отдельной вкладке (cookie работают как везде).

Вход администратора:  admin@example.com / StudyAdmin123
Логи:                 docker compose logs -f backend
Остановка:            docker compose down
============================================================================
TXT
