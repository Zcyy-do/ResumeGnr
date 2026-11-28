from __future__ import annotations

import re
import shutil
from io import BytesIO
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024
SUPPORTED_SUFFIXES = {".pdf", ".docx", ".txt", ".md"}
# pypdf 提取到的字符少于此值时视为扫描版，尝试可选 OCR 回退
MIN_PDF_TEXT_CHARS = 16
_OCR_INSTALL_HINT = (
    "请安装可选依赖 pip install pytesseract pdf2image，"
    "并安装系统程序 Tesseract 与 Poppler（确保 tesseract、pdftoppm 在 PATH 中）；"
    "也可直接粘贴简历文字。"
)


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
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    extracted = len(text.strip())
    if extracted >= MIN_PDF_TEXT_CHARS:
        return text
    return _ocr_pdf(data, extracted)


def _ocr_pdf(data: bytes, extracted: int) -> str:
    """扫描版 PDF 的可选 OCR 回退；依赖不足时给出可操作的中文提示。"""
    try:
        import pytesseract
        from pdf2image import convert_from_bytes
    except ImportError as exc:
        raise ParseError(
            f"该 PDF 可能是扫描版，仅提取到 {extracted} 个字符，缺少 OCR 依赖（{exc.name}）。"
            + _OCR_INSTALL_HINT
        ) from exc

    missing = [name for name in ("tesseract", "pdftoppm") if shutil.which(name) is None]
    if missing:
        raise ParseError(
            f"该 PDF 可能是扫描版，仅提取到 {extracted} 个字符，系统 OCR 程序缺失："
            + "、".join(missing)
            + "。"
            + _OCR_INSTALL_HINT
        )

    try:
        images = convert_from_bytes(data)
        return "\n".join(
            pytesseract.image_to_string(image, lang="chi_sim+eng") for image in images
        )
    except Exception as exc:
        raise ParseError(
            f"OCR 识别失败：{exc}；请确认 Tesseract 已安装中文语言包（chi_sim），或直接粘贴简历文字。"
        ) from exc


def _clean(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)