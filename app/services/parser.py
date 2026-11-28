from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024
SUPPORTED_SUFFIXES = {".pdf", ".docx", ".txt", ".md"}


class ParseError(ValueError):
    pass


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ParseError("文件超过 10MB，请压缩后重试")
    suffix = Path(filename or "").suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ParseError("仅支持 PDF / DOCX / TXT / MD")

    if suffix == ".docx":
        text = _from_docx(data)
    elif suffix == ".pdf":
        text = _from_pdf(data)
    else:
        text = data.decode("utf-8", errors="ignore")

    text = _clean(text)
    if not text:
        raise ParseError("未提取到文本，可能是扫描版 PDF，请粘贴文字或使用 OCR")
    return text


def _from_docx(data: bytes) -> str:
    from docx import Document

    doc = Document(BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" ".join(cells))
    return "\n".join(parts)


def _from_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _clean(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)