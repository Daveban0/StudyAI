"""Общие FastAPI-зависимости.

На этапе 3 сюда добавятся: get_current_user, get_current_admin, CSRF-проверка.
"""
from __future__ import annotations

from app.database.session import get_db

__all__ = ["get_db"]
