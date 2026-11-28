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