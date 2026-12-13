"""Извлечение текста из PDF и текстовых файлов (локально, без ИИ).

Ограничения: число страниц и символов — защита от перегрузки.
"""
from __future__ import annotations

import io
import logging

from app.core.exceptions import (
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)

logger = logging.getLogger(__name__)

MAX_PDF_PAGES = 15
MAX_TEXT_CHARS = 100_000
ALLOWED_TEXT_EXTENSIONS = {".txt", ".md"}


def extract_pdf_text(data: bytes) -> str:
    """Извлекает текст из PDF (первые MAX_PDF_PAGES страниц)."""
    if not data.startswith(b"%PDF"):
        raise UnsupportedMediaTypeError("Файл не является PDF-документом.")
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        parts: list[str] = []
        total = 0
        for page in reader.pages[:MAX_PDF_PAGES]:
            text = page.extract_text() or ""
            parts.append(text)
            total += len(text)
            if total >= MAX_TEXT_CHARS:
                break
        result = "\n".join(parts)[:MAX_TEXT_CHARS].strip()
    except Exception:  # noqa: BLE001
        logger.warning("Не удалось извлечь текст из PDF")
        raise UnsupportedMediaTypeError(
            "Не удалось прочитать PDF: файл повреждён или содержит только "
            "сканы. Загрузите фото задания — оно попадёт в vision-модель."
        )
    if not result:
        raise UnsupportedMediaTypeError(
            "PDF не содержит текста (возможно, скан). Загрузите фото задания "
            "или TXT/MD-файл с условием."
        )
    return result


def extract_text_file(data: bytes, filename: str) -> str:
    """Читает TXT/MD с поддержкой UTF-8 и Windows-1251."""
    if b"\x00" in data[:4096]:
        raise UnsupportedMediaTypeError(
            "Файл похоже на бинарный — загрузите TXT или MD с условием."
        )

    text: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            text = data.decode(encoding)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if text is None:
        text = data.decode("latin-1", errors="replace")

    text = text[:MAX_TEXT_CHARS].strip()
    if not text:
        raise UnsupportedMediaTypeError("Файл пуст.")
    return text


def validate_size(size: int, max_bytes: int) -> None:
    if size > max_bytes:
        mb = max_bytes // (1024 * 1024)
        raise PayloadTooLargeError(
            f"Файл слишком большой (максимум {mb} МБ)."
        )
