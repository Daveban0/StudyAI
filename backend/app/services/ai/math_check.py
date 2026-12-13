"""Безопасная детерминированная проверка арифметики в ответах ИИ (sympy).

НИКОГДА не выполняет произвольный код (никаких eval/exec): используются
только sympy.sympify с ограниченным набором имён и безопасными
преобразованиями выражений.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from sympy import N
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication,
    parse_expr,
    standard_transformations,
)

logger = logging.getLogger(__name__)

# «Итог: 12 + 30 = 42» или «3 * (4 + 5) = 27»
_RESULT_PATTERN = re.compile(
    r"Итог:\s*\$?\$?\s*(?P<expr>[0-9+\-*/^().,\s]+?)\s*=\s*"
    r"(?P<value>[-+]?[0-9]+(?:[.,][0-9]+)?)\s*\$?\$?",
    re.IGNORECASE,
)

_ALLOWED_NAMES = {
    "Integer": __import__("sympy").Integer,
    "Float": __import__("sympy").Float,
    "Rational": __import__("sympy").Rational,
    "sqrt": __import__("sympy").sqrt,
    "pi": __import__("sympy").pi,
    "E": __import__("sympy").E,
    "Abs": __import__("sympy").Abs,
}


@dataclass
class MathWarning:
    expression: str
    claimed: str
    computed: str


def safe_eval_arithmetic(expr: str) -> str | None:
    """Безопасно вычисляет арифметическое выражение строкой.

    Возвращает строковое значение или None, если выражение
    не является допустимой арифметикой.
    """
    expr = expr.strip().replace(",", ".")
    if not expr or len(expr) > 200:
        return None
    # Только символы арифметики (букв/функций/присваиваний нет)
    if not re.fullmatch(r"[0-9+\-*/^().\s]+", expr):
        return None
    try:
        transformations = standard_transformations + (
            convert_xor,  # «^» = возведение в степень, не XOR
            implicit_multiplication,
        )
        parsed = parse_expr(
            expr,
            local_dict=_ALLOWED_NAMES,
            transformations=transformations,
            evaluate=True,
        )
        value = N(parsed, 12)
        # Отбрасываем хвостовые нули: 27.000000 → 27
        text = str(value)
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text
    except Exception:  # noqa: BLE001 — любая ошибка парсинга → пропуск
        return None


def verify_result_lines(text: str) -> list[MathWarning]:
    """Находит строки «Итог: <выражение> = <число>» и сверяет вычисление."""
    warnings: list[MathWarning] = []
    for match in _RESULT_PATTERN.finditer(text):
        expr = match.group("expr")
        claimed_raw = match.group("value").replace(",", ".")
        computed = safe_eval_arithmetic(expr)
        if computed is None:
            continue
        try:
            claimed_norm = str(float(claimed_raw)).rstrip("0").rstrip(".")
            computed_norm = str(float(computed)).rstrip("0").rstrip(".")
        except ValueError:
            continue
        if abs(float(claimed_norm) - float(computed_norm)) > 1e-6:
            warnings.append(
                MathWarning(
                    expression=expr,
                    claimed=match.group("value"),
                    computed=computed,
                )
            )
    return warnings
