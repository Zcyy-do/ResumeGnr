from io import BytesIO

import pytest
from docx import Document

from app.services.parser import ParseError, extract_text


def _docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("张三 · 高级后端工程师", level=1)
    doc.add_paragraph("负责支付系统重构，延迟从 800ms 降至 220ms")
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_docx_extract():
    text = extract_text("resume.docx", _docx_bytes())
    assert "张三" in text
    assert "支付系统重构" in text


def test_txt_extract():
    assert "李明" in extract_text("resume.txt", "李明 后端工程师 7 年".encode("utf-8"))


def test_pdf_extract(tmp_path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    path = tmp_path / "resume.pdf"
    c = canvas.Canvas(str(path))
    c.setFont("STSong-Light", 12)
    c.drawString(50, 700, "张三 高级后端工程师 负责支付系统重构")
    c.save()
    assert "张三" in extract_text("resume.pdf", path.read_bytes())


def test_unsupported_suffix():
    with pytest.raises(ParseError):
        extract_text("resume.exe", b"x")


def test_blank_content_rejected():
    with pytest.raises(ParseError):
        extract_text("resume.txt", b"   \n  ")


def test_store_versions_grouped(tmp_path, monkeypatch):
    import app.store as store

    monkeypatch.setattr(store, "_DB", tmp_path / "test.db")
    store.init_db()
    profile = {"basics": {"name": "张三", "email": "a@example.com"}, "experiences": [{"company": "A", "points": ["负责X"]}]}
    v1 = store.create_version(profile, "JD-1", "modern", {"ats_score": 80}, {}, {"summary": "s"}, "s1")
    profile["experiences"][0]["points"].append("补充")
    v2 = store.create_version(profile, "JD-2", "minimal", {"ats_score": 86}, {}, {"summary": "s2"}, "s2")
    assert v1["profile_id"] == v2["profile_id"]
    assert len(store.list_versions(v1["profile_id"])) == 2
    assert store.list_profiles()[0]["version_count"] == 2


def _blank_pdf_bytes() -> bytes:
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.showPage()
    c.save()
    return buf.getvalue()


def test_scanned_pdf_without_ocr_deps(monkeypatch):
    import sys

    data = _blank_pdf_bytes()
    monkeypatch.setitem(sys.modules, "pytesseract", None)
    monkeypatch.setitem(sys.modules, "pdf2image", None)
    with pytest.raises(ParseError) as excinfo:
        extract_text("scan.pdf", data)
    message = str(excinfo.value)
    assert "扫描版" in message
    assert "pytesseract" in message and "pdf2image" in message
    assert "Tesseract" in message and "Poppler" in message


def test_scanned_pdf_missing_system_ocr(monkeypatch):
    import sys
    import types

    import app.services.parser as parser

    data = _blank_pdf_bytes()
    monkeypatch.setitem(sys.modules, "pytesseract", types.SimpleNamespace())
    monkeypatch.setitem(
        sys.modules,
        "pdf2image",
        types.SimpleNamespace(convert_from_bytes=lambda blob: ["page-image"]),
    )
    monkeypatch.setattr(parser.shutil, "which", lambda name: None)
    with pytest.raises(ParseError) as excinfo:
        extract_text("scan.pdf", data)
    assert "tesseract" in str(excinfo.value)
    assert "pdftoppm" in str(excinfo.value)


def test_scanned_pdf_ocr_fallback(monkeypatch):
    import sys
    import types

    import app.services.parser as parser

    data = _blank_pdf_bytes()
    monkeypatch.setitem(
        sys.modules,
        "pytesseract",
        types.SimpleNamespace(image_to_string=lambda image, lang=None: "识别出的简历内容"),
    )
    monkeypatch.setitem(
        sys.modules,
        "pdf2image",
        types.SimpleNamespace(convert_from_bytes=lambda blob: ["page-image"]),
    )
    monkeypatch.setattr(parser.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert "识别出的简历内容" in extract_text("scan.pdf", data)