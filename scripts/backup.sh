#!/usr/bin/env bash
# ============================================================================
# Study AI — резервное копирование PostgreSQL.
#
# Использование:
#   ./scripts/backup.sh                 # копия в ./backups
#   BACKUP_DIR=/mnt/backups ./scripts/backup.sh
#   RETENTION_DAYS=30 ./scripts/backup.sh
#
# Скрипт сам выбирает способ:
#   1) docker compose (контейнер postgres из docker-compose.yml) — pg_dump внутри;
#   2) локальный pg_dump с параметрами из .env / переменных окружения.
#
# Формат: custom (-Fc) — восстанавливается через pg_restore, сжимается сам.
# Пароли и ключи в лог не выводятся.
# ============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"

# --- значения по умолчанию (совпадают с .env.example) ---
DB_USER="${POSTGRES_USER:-studyai}"
DB_NAME="${POSTGRES_DB:-studyai}"
DB_HOST="${POSTGRES_HOST:-localhost}"
DB_PORT="${POSTGRES_PORT:-5432}"

if [ -f .env ]; then
    # shellcheck disable=SC1091
    set -a; . ./.env; set +a
    DB_USER="${POSTGRES_USER:-$DB_USER}"
    DB_NAME="${POSTGRES_DB:-$DB_NAME}"
    DB_HOST="${POSTGRES_HOST:-$DB_HOST}"
    DB_PORT="${POSTGRES_PORT:-$DB_PORT}"
fi

mkdir -p "$BACKUP_DIR"
OUT="$BACKUP_DIR/studyai-$TIMESTAMP.dump"

compose_running() {
    command -v docker >/dev/null 2>&1 || return 1
    docker compose ps --status running postgres 2>/dev/null | grep -q "postgres" || return 1
    return 0
}

echo "[backup] база: $DB_NAME, пользователь: $DB_USER"

if compose_running; then
    echo "[backup] способ: docker compose exec postgres pg_dump"
    docker compose exec -T postgres \
        pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$OUT"
elif command -v pg_dump >/dev/null 2>&1; then
    echo "[backup] способ: локальный pg_dump ($DB_HOST:$DB_PORT)"
    PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_dump \
        -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -Fc > "$OUT"
else
    echo "[backup] ОШИБКА: нет ни запущенного контейнера postgres, ни pg_dump." >&2
    echo "         Запустите docker compose или установите postgresql-client." >&2
    exit 1
fi

if [ ! -s "$OUT" ]; then
    echo "[backup] ОШИБКА: файл копии пуст — проверьте доступность БД." >&2
    rm -f "$OUT"
    exit 1
fi

SIZE="$(du -h "$OUT" | cut -f1)"
echo "[backup] готово: $OUT ($SIZE)"

# --- ротация старых копий ---
if [ "$RETENTION_DAYS" -gt 0 ]; then
    DELETED="$(find "$BACKUP_DIR" -name 'studyai-*.dump' -type f -mtime "+$RETENTION_DAYS" -print -delete | wc -l | tr -d ' ')"
    if [ "$DELETED" -gt 0 ]; then
        echo "[backup] удалено старых копий: $DELETED (храним $RETENTION_DAYS дней)"
    fi
fi

echo "[backup] копий в каталоге: $(find "$BACKUP_DIR" -name 'studyai-*.dump' -type f | wc -l | tr -d ' ')"
