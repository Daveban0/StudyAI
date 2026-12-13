#!/usr/bin/env bash
# ============================================================================
# Study AI — восстановление PostgreSQL из копии, созданной scripts/backup.sh.
#
# Использование:
#   ./scripts/restore.sh backups/studyai-20261213-120000.dump
#   ./scripts/restore.sh --yes backups/studyai-20261213-120000.dump
#
# ВНИМАНИЕ: текущие данные в базе будут заменены (pg_restore --clean).
# Перед восстановлением рекомендуется остановить backend:
#   docker compose stop backend
# ============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

ASSUME_YES=0
if [ "${1:-}" = "--yes" ] || [ "${1:-}" = "-y" ]; then
    ASSUME_YES=1
    shift
fi

FILE="${1:-}"
if [ -z "$FILE" ] || [ ! -f "$FILE" ]; then
    echo "Использование: $0 [--yes] <файл.dump>" >&2
    exit 1
fi
FILE="$(cd "$(dirname "$FILE")" && pwd)/$(basename "$FILE")"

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

if [ "$ASSUME_YES" -ne 1 ]; then
    echo "Будут заменены данные базы «$DB_NAME» копией:"
    echo "  $FILE"
    printf "Продолжить? [y/N] "
    read -r answer
    case "$answer" in
        y|Y|yes|YES) ;;
        *) echo "Отменено."; exit 0 ;;
    esac
fi

compose_running() {
    command -v docker >/dev/null 2>&1 || return 1
    docker compose ps --status running postgres 2>/dev/null | grep -q "postgres" || return 1
    return 0
}

if compose_running; then
    echo "[restore] способ: docker compose exec postgres pg_restore"
    docker compose exec -T postgres \
        pg_restore -U "$DB_USER" -d "$DB_NAME" --clean --if-exists --no-owner \
        < "$FILE"
elif command -v pg_restore >/dev/null 2>&1; then
    echo "[restore] способ: локальный pg_restore ($DB_HOST:$DB_PORT)"
    PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_restore \
        -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
        --clean --if-exists --no-owner < "$FILE"
else
    echo "[restore] ОШИБКА: нет ни контейнера postgres, ни pg_restore." >&2
    exit 1
fi

echo "[restore] готово. Перезапустите backend: docker compose restart backend"
