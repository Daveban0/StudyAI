#!/bin/sh
# ============================================================================
# Study AI backend — точка входа контейнера.
#
# 1) ждёт доступности PostgreSQL (до 60 секунд);
# 2) накатывает Alembic-миграции до head (идемпотентно);
# 3) запускает переданную команду (uvicorn).
#
# Миграции выполняются на старте, чтобы первый запуск `docker compose up -d`
# сразу давал рабочую схему.
# ============================================================================
set -e

PYTHON_BIN="${PYTHON_BIN:-python}"

echo "[entrypoint] ожидание PostgreSQL…"
i=0
until "$PYTHON_BIN" - <<'PY'
import asyncio
import sys

from app.database.session import ping_database


async def main() -> None:
    ok = await ping_database()
    sys.exit(0 if ok else 1)


asyncio.run(main())
PY
do
    i=$((i + 1))
    if [ "$i" -ge 30 ]; then
        echo "[entrypoint] PostgreSQL недоступен — проверьте DATABASE_URL/POSTGRES_*" >&2
        exit 1
    fi
    sleep 2
done

echo "[entrypoint] применение миграций (alembic upgrade head)…"
alembic upgrade head

echo "[entrypoint] запуск: $*"
exec "$@"
