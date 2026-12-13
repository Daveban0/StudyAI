"""Проверка миграций в изолированной среде (запускается тестом как subprocess).

1) свежий PostgreSQL → alembic upgrade head → 20 таблиц;
2) alembic downgrade base → таблиц нет;
3) alembic upgrade head → схема создаётся снова.
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
from urllib.parse import parse_qs, urlparse

import pgserver
import psycopg2

EXPECTED_TABLES = 20  # + announcements (этап 11)
BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    data_dir = pathlib.Path(tempfile.mkdtemp(prefix="studyai-mig-"))
    srv = pgserver.get_server(data_dir)
    try:
        host = parse_qs(urlparse(srv.get_uri()).query)["host"][0]
        conn = psycopg2.connect(host=host, dbname="postgres", user="postgres")
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("CREATE DATABASE studyai_migrate")
        conn.close()

        env = dict(os.environ)
        env["DATABASE_URL"] = (
            f"postgresql+asyncpg://postgres@/studyai_migrate?host={host}"
        )
        env["ENVIRONMENT"] = "test"

        import subprocess

        def alembic(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(
                [sys.executable, "-m", "alembic", "-c", "alembic.ini", *args],
                cwd=BACKEND_DIR,
                env=env,
                capture_output=True,
                text=True,
            )

        def table_count() -> int:
            c = psycopg2.connect(
                host=host, dbname="studyai_migrate", user="postgres"
            )
            with c.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM information_schema.tables "
                    "WHERE table_schema='public' AND table_type='BASE TABLE' "
                    "AND table_name != 'alembic_version'"
                )
                n = int(cur.fetchone()[0])
            c.close()
            return n

        # 1) upgrade
        r = alembic("upgrade", "head")
        if r.returncode != 0:
            print(r.stdout, r.stderr)
            return 1
        n = table_count()
        assert n == EXPECTED_TABLES, f"после upgrade: {n} != {EXPECTED_TABLES}"
        print(f"upgrade head OK: {n} таблиц")

        # 2) downgrade
        r = alembic("downgrade", "base")
        if r.returncode != 0:
            print(r.stdout, r.stderr)
            return 1
        n = table_count()
        assert n == 0, f"после downgrade: ожидалось 0, есть {n}"
        print("downgrade base OK: 0 таблиц")

        # 3) upgrade снова
        r = alembic("upgrade", "head")
        if r.returncode != 0:
            print(r.stdout, r.stderr)
            return 1
        n = table_count()
        assert n == EXPECTED_TABLES, f"после повторного upgrade: {n}"
        print(f"повторный upgrade OK: {n} таблиц")

        print("MIGRATION CHECK PASSED")
        return 0
    finally:
        srv.cleanup()


if __name__ == "__main__":
    sys.exit(main())
