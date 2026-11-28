from __future__ import annotations

import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from pypdf import PdfReader

from app.schemas import Basics, Bullet, Education, Experience, Project, ResumeIR, SkillGroup
from app.services.render import TEMPLATE_FILES, render_docx, render_html, render_pdf_reportlab


def _ir():
    return ResumeIR(
        basics=Basics(name="李明", title="高级后端工程师", phone="13812345678", email="liming@example.com", location="杭州"),
        summary="7 年后端经验，专注高并发与分布式系统。",
        experiences=[
            Experience(
                company="某互联网公司",
                role="高级后端工程师",
                start="2021.03",
                end="至今",
                evidence_id="exp-0",
                bullets=[Bullet(text="主导支付核心链路重构，延迟从 800ms 降至 220ms", evidence_id="exp-0")],
            )
        ],
        projects=[Project(name="支付网关", role="负责人", evidence_id="proj-0", bullets=[Bullet(text="可用性达到 99.99%", evidence_id="proj-0")])],
        educations=[Education(school="某大学", major="计算机", degree="本科", start="2014", end="2018")],
        skills=[SkillGroup(name="语言", items=["Java", "Go"])],
        evidence={"exp-0": "主导支付核心链路重构，延迟从 800ms 降至 220ms", "proj-0": "可用性达到 99.99%"},
    )


def test_html_all_templates_contain_name():
    for template in TEMPLATE_FILES:
        html = render_html(_ir(), template)
        assert "李明" in html
        assert "高级后端工程师" in html


def test_unknown_template_falls_back():
    assert "李明" in render_html(_ir(), "does-not-exist")


def test_reportlab_pdf_all_templates(tmp_path):
    for template in TEMPLATE_FILES:
        path = tmp_path / f"{template}.pdf"
        render_pdf_reportlab(_ir(), path, template)
        assert path.exists()
        assert path.read_bytes()[:5] == b"%PDF-"
        assert path.stat().st_size > 1000


def _docx_bottom_border_size(paragraph) -> int | None:
    p_pr = paragraph._p.pPr
    if p_pr is None:
        return None
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        return None
    bottom = p_bdr.find(qn("w:bottom"))
    return None if bottom is None else int(bottom.get(qn("w:sz")))


def _pdf_text_x(page, needle: str) -> float:
    xs: list[float] = []

    def visit(text, cm, tm, font, size):
        if needle in text:
            xs.append(cm[4] + tm[4])

    page.extract_text(visitor_text=visit)
    assert xs, f"{needle!r} not found in PDF text"
    return xs[0]


_WIDTH_LINE = re.compile(r"^\s*(\d*\.?\d+)\s+w\s*$")
_STROKE_LINE = re.compile(r"\bl\s+S\s*$")


def _pdf_line_widths(path) -> list[float]:
    stream = PdfReader(str(path)).pages[0].get_contents().get_data().decode("latin-1")
    widths: list[float] = []
    pending: float | None = None
    for line in stream.splitlines():
        match = _WIDTH_LINE.match(line)
        if match:
            pending = float(match.group(1))
        if _STROKE_LINE.search(line) and pending is not None:
            widths.append(pending)
            pending = None
    return widths


def test_docx_templates_have_distinct_header_layout(tmp_path):
    layouts = {}
    for template in TEMPLATE_FILES:
        path = tmp_path / f"{template}.docx"
        render_docx(_ir(), path, template)
        name, title, contact = Document(str(path)).paragraphs[:3]
        layouts[template] = (
            name.alignment,
            title.alignment,
            contact.alignment,
            _docx_bottom_border_size(contact),
        )

    assert layouts["modern"] == (
        WD_ALIGN_PARAGRAPH.CENTER,
        WD_ALIGN_PARAGRAPH.CENTER,
        WD_ALIGN_PARAGRAPH.CENTER,
        18,
    )
    assert layouts["professional"] == (
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.RIGHT,
        6,
    )
    assert layouts["minimal"] == (
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.LEFT,
        None,
    )


def test_reportlab_templates_have_distinct_header_layout(tmp_path):
    positions = {}
    line_widths = {}
    for template in TEMPLATE_FILES:
        path = tmp_path / f"{template}.pdf"
        render_pdf_reportlab(_ir(), path, template)
        page = PdfReader(str(path)).pages[0]
        positions[template] = (
            _pdf_text_x(page, "李明"),
            _pdf_text_x(page, "高级后端工程师"),
            _pdf_text_x(page, "13812345678"),
        )
        line_widths[template] = _pdf_line_widths(path)

    assert positions["modern"][0] > 200
    assert positions["modern"][1] > 180
    assert positions["modern"][2] > 150
    assert positions["professional"][0] < 100
    assert positions["professional"][1] < 100
    assert positions["professional"][2] > 300
    assert positions["minimal"][0] < 100
    assert positions["minimal"][1] < 100
    assert positions["minimal"][2] < 100
    assert line_widths["modern"] == [2.25]
    assert line_widths["professional"] == [0.75]
    assert line_widths["minimal"] == []