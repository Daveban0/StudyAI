"""Обработка изображений: проверка сигнатуры, удаление EXIF, сжатие.

Файлы обрабатываются в памяти и не сохраняются на диск.
"""
from __future__ import annotations

import io
import logging

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import UnsupportedMediaTypeError

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_DIMENSION = 2200      # читаемость текста сохраняем
JPEG_QUALITY = 85


def validate_and_process_image(data: bytes) -> tuple[bytes, str]:
    """Проверяет сигнатуру, удаляет EXIF, сжимает при необходимости.

    Возвращает (данные_для_отправки, mime_type).
    """
    if not data:
        raise UnsupportedMediaTypeError("Пустой файл изображения.")

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError):
        raise UnsupportedMediaTypeError(
            "Файл не распознан как изображение (JPG, PNG или WEBP). "
            "Проверьте формат файла."
        )

    if img.format not in ALLOWED_IMAGE_FORMATS:
        raise UnsupportedMediaTypeError(
            f"Формат изображения {img.format} не поддерживается. "
            "Используйте JPG, PNG или WEBP."
        )

    # Удаление EXIF-метаданных: создаём «чистое» изображение
    clean = ImageOps.exif_transpose(img) or img
    if clean.mode == "RGBA":
        background = Image.new("RGB", clean.size, (255, 255, 255))
        background.paste(clean, mask=clean.split()[-1])
        clean = background
    elif clean.mode != "RGB":
        clean = clean.convert("RGB")

    # Аккуратное сжатие слишком больших фото (без потери читаемости текста)
    if max(clean.size) > MAX_DIMENSION:
        clean.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    clean.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return out.getvalue(), "image/jpeg"


def image_has_exif(data: bytes) -> bool:
    """Диагностика: есть ли EXIF (используется в тестах)."""
    try:
        img = Image.open(io.BytesIO(data))
        return bool(img.getexif())
    except Exception:  # noqa: BLE001
        return False
