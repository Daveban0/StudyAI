"""Тест: Alembic-миграции работают в обе стороны на чистой базе."""
from __future__ import annotations

import pathlib
import subprocess
import sys

CHECK_SCRIPT = pathlib.Path(__file__).parent / "migration_check.py"


def test_migrations_upgrade_downgrade_upgrade() -> None:
    result = subprocess.run(
        [sys.executable, str(CHECK_SCRIPT)],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, (
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert "MIGRATION CHECK PASSED" in result.stdout
