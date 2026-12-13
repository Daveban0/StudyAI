"""Создание первого администратора (bootstrap).

Два способа:
1. Переменные INITIAL_ADMIN_EMAIL/INITIAL_ADMIN_PASSWORD — создаются один раз
   при старте приложения, если администраторов ещё нет.
2. CLI: `python -m app.cli create-admin --email a@b.c --name "Админ"`
   (пароль вводится скрыто или берётся из INITIAL_ADMIN_PASSWORD).

Пароль никогда не пишется в лог.
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import logging
import sys

from app.core.config import settings
from app.core.security import hash_password
from app.database.repositories import UserRepository
from app.database.session import get_session_factory
from app.services.admin.bootstrap import MIN_PASSWORD_LENGTH, ensure_initial_admin  # noqa: F401

logger = logging.getLogger(__name__)

async def _create_admin(email: str, name: str, password: str) -> int:
    email = email.strip().lower()
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit(
            f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов."
        )
    async with get_session_factory()() as session:
        repo = UserRepository(session)
        existing = await repo.get_by_email(email)
        if existing is not None:
            await repo.set_role(existing.id, "admin")
            await session.commit()
            print(f"Пользователь {email} повышен до администратора.")
            return existing.id
        user = await repo.create(
            email=email,
            name=name,
            password_hash=hash_password(password),
            role="admin",
        )
        await session.commit()
        print(f"Администратор {email} создан (id={user.id}).")
        return user.id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli", description="Утилиты Study AI")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin", help="Создать администратора")
    create.add_argument("--email", required=True)
    create.add_argument("--name", default="Администратор")
    create.add_argument(
        "--password",
        default=None,
        help="Пароль (по умолчанию берётся из INITIAL_ADMIN_PASSWORD или вводится скрыто)",
    )
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        password = args.password or settings.INITIAL_ADMIN_PASSWORD
        if not password:
            password = getpass.getpass("Пароль администратора: ")
            if password != getpass.getpass("Повторите пароль: "):
                print("Пароли не совпадают.", file=sys.stderr)
                return 2
        asyncio.run(_create_admin(args.email, args.name, password))
        return 0
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
