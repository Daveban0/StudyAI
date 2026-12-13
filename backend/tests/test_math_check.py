"""Тесты безопасной проверки арифметики (sympy, без eval/exec)."""
from __future__ import annotations

from app.services.ai.math_check import safe_eval_arithmetic, verify_result_lines


def test_safe_eval_basic_arithmetic() -> None:
    assert safe_eval_arithmetic("2 + 2") == "4"
    assert safe_eval_arithmetic("12 + 30") == "42"
    assert safe_eval_arithmetic("3 * (4 + 5)") == "27"
    assert safe_eval_arithmetic("100 / 4") == "25"
    assert safe_eval_arithmetic("2 ^ 10") == "1024"


def test_safe_eval_rejects_code() -> None:
    """Категорически никакого eval/exec: код отклоняется на парсинге."""
    assert safe_eval_arithmetic("__import__('os').system('ls')") is None
    assert safe_eval_arithmetic("open('/etc/passwd')") is None
    assert safe_eval_arithmetic("1; import os") is None
    assert safe_eval_arithmetic("lambda: 1") is None
    assert safe_eval_arithmetic("") is None


def test_verify_result_lines_detects_mismatch() -> None:
    text = "Шаг 1: 5 + 5 = 10\nИтог: 12 + 30 = 41"
    warnings = verify_result_lines(text)
    assert len(warnings) == 1
    assert warnings[0].claimed == "41"
    assert warnings[0].computed == "42"


def test_verify_result_lines_ok_when_correct() -> None:
    text = "Итог: 12 + 30 = 42\nИтог: 3 * (4 + 5) = 27"
    assert verify_result_lines(text) == []


def test_verify_ignores_non_arithmetic() -> None:
    text = "Итог: результат зависит от условий = 42"
    assert verify_result_lines(text) == []
