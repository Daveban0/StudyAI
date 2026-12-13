"""Тесты обработки документов: изображения (EXIF, сжатие), PDF, текст."""
from __future__ import annotations

import io

import pytest
from PIL import Image

from app.core.exceptions import (
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from app.services.documents import (
    extract_pdf_text,
    extract_text_file,
    validate_and_process_image,
    validate_size,
)
from app.services.documents.images import image_has_exif


def make_jpeg(with_exif: bool = True) -> bytes:
    img = Image.new("RGB", (400, 300), color=(200, 30, 30))
    exif = None
    if with_exif:
        exif = img.getexif()
        exif[271] = "TestCameraModel"  # Make
        exif[305] = "SoftwareXYZ"       # Software
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif or b"")
    return buf.getvalue()


# ===================== Изображения =====================
def test_image_exif_is_removed() -> None:
    raw = make_jpeg(with_exif=True)
    assert image_has_exif(raw)  # исходник содержит EXIF

    processed, mime = validate_and_process_image(raw)
    assert mime == "image/jpeg"
    assert not image_has_exif(processed)  # EXIF удалён
    assert len(processed) > 0


def test_image_rejects_non_image_bytes() -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        validate_and_process_image(b"this is definitely not an image")


def test_image_rejects_empty() -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        validate_and_process_image(b"")


def test_large_image_is_compressed() -> None:
    img = Image.new("RGB", (4000, 3000), color=(10, 120, 200))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()

    processed, _ = validate_and_process_image(raw)
    opened = Image.open(io.BytesIO(processed))
    assert max(opened.size) <= 2200  # ужат до лимита
    assert len(processed) < len(raw) or len(processed) < 500_000


# ===================== PDF =====================
def _make_pdf(text: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(72, 720, text)
    c.save()
    return buf.getvalue()


def test_pdf_text_extraction() -> None:
    raw = _make_pdf("Реши уравнение: 2x + 6 = 14")
    text = extract_pdf_text(raw)
    assert "2x + 6 = 14" in text


def test_pdf_rejects_non_pdf_signature() -> None:
    with pytest.raises(UnsupportedMediaTypeError, match="PDF"):
        extract_pdf_text(b"not a pdf at all")


def test_pdf_scanned_without_text_gives_helpful_error() -> None:
    # PDF без текстового слоя (пустой холст)
    raw = _make_pdf("")
    with pytest.raises(UnsupportedMediaTypeError, match="PDF"):
        extract_pdf_text(raw)


# ===================== Текстовые файлы =====================
def test_txt_utf8() -> None:
    text = extract_text_file("Условие: найти x".encode("utf-8"), "a.txt")
    assert "найти x" in text


def test_txt_cp1251() -> None:
    text = extract_text_file("Условие: найти x".encode("cp1251"), "a.txt")
    assert "найти x" in text


def test_txt_binary_rejected() -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        extract_text_file(b"\x00\x01\x02binary", "a.txt")


def test_empty_txt_rejected() -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        extract_text_file(b"   \n  ", "a.txt")


def test_size_limit() -> None:
    validate_size(1024, 10 * 1024 * 1024)
    with pytest.raises(PayloadTooLargeError):
        validate_size(11 * 1024 * 1024, 10 * 1024 * 1024)
