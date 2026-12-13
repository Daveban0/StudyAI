"""Экспорт конспектов в PDF с корректной кириллицей (DejaVu Sans).

Шрифт ищется в стандартных путях; в Docker-образе ставится
пакет fonts-dejavu-core.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

logger = logging.getLogger(__name__)

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "C:/Windows/Fonts/arial.ttf",
)

FONT_NAME = "StudySans"
_font_registered = False


def _ensure_font() -> bool:
    global _font_registered
    if _font_registered:
        return True
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                pdfmetrics.registerFont(TTFont(FONT_NAME, path))
                _font_registered = True
                return True
            except Exception:  # noqa: BLE001
                logger.warning("Не удалось зарегистрировать шрифт %s", path)
    return False


def _strip_md(line: str) -> str:
    """Упрощённое превращение Markdown в plain text для PDF."""
    line = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", line)   # images
    line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)    # links
    line = line.replace("**", "").replace("__", "").replace("`", "")
    line = re.sub(r"\$+\s*([^$]+?)\s*\$+", r"\1", line)     # math delimiters
    line = re.sub(r"^#{1,6}\s*", "", line)                  # headings
    line = line.replace("|", " ")
    return line.strip()


def export_note_pdf(
    *,
    title: str,
    content: str,
    subject: str | None,
    author: str,
) -> bytes:
    """Генерирует PDF конспекта. Кидает RuntimeError, если шрифт недоступен."""
    if not _ensure_font():
        raise RuntimeError("DejaVu-шрифт не найден — PDF-экспорт недоступен.")

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=title[:100],
        author=author[:100],
    )

    h_style = ParagraphStyle(
        "H", fontName=FONT_NAME, fontSize=18, leading=24, spaceAfter=6
    )
    meta_style = ParagraphStyle(
        "Meta", fontName=FONT_NAME, fontSize=9, leading=12,
        textColor=(90, 90, 90), spaceAfter=12,
    )
    body_style = ParagraphStyle(
        "Body", fontName=FONT_NAME, fontSize=11, leading=16, spaceAfter=6
    )
    heading_style = ParagraphStyle(
        "H2", fontName=FONT_NAME, fontSize=14, leading=19,
        spaceBefore=10, spaceAfter=4,
    )

    story = [
        Paragraph(_escape(title), h_style),
        Paragraph(
            _escape(
                f"Предмет: {subject or '—'} · "
                f"Study AI · {datetime.now(timezone.utc).strftime('%d.%m.%Y %H:%M')} UTC"
            ),
            meta_style,
        ),
        Spacer(1, 4 * mm),
    ]

    for raw_line in content.splitlines():
        line = _strip_md(raw_line)
        if not line:
            story.append(Spacer(1, 2 * mm))
            continue
        if raw_line.strip().startswith("#"):
            story.append(Paragraph(_escape(line), heading_style))
        else:
            story.append(Paragraph(_escape(line), body_style))

    doc.build(story)
    return buffer.getvalue()


def _escape(text: str) -> str:
    """Экранирование XML-символов для Paragraph (защита от поломки разметки)."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
