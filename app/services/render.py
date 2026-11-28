from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import settings
from app.schemas import ResumeIR

_CJK_FONT = "Noto Sans CJK SC"

TEMPLATE_FILES = {
    "modern": "resume_modern.html",
    "professional": "resume_professional.html",
    "minimal": "resume_minimal.html",
}

TEMPLATE_STYLES = {
    "modern": {"accent": RGBColor(0x1F, 0x3A, 0x5F), "hex": "#1F3A5F"},
    "professional": {"accent": RGBColor(0x0F, 0x2A, 0x43), "hex": "#0F2A43"},
    "minimal": {"accent": RGBColor(0x11, 0x11, 0x11), "hex": "#111111"},
}

# 版式差异：对齐方式、页眉分隔线粗细、章节标题是否使用强调色。
TEMPLATE_LAYOUTS = {
    "modern": {"heading": "center", "contact": "center", "rule_pt": 2.25, "accent_headings": True},
    "professional": {"heading": "left", "contact": "right", "rule_pt": 0.75, "accent_headings": True},
    "minimal": {"heading": "left", "contact": "left", "rule_pt": 0, "accent_headings": False},
}

_DOCX_ALIGN = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
}

_env = Environment(
    loader=FileSystemLoader(str(settings.template_dir)),
    autoescape=select_autoescape(["html"]),
)


def normalize_template(name: str | None) -> str:
    return name if name in TEMPLATE_FILES else settings.default_template


def render_html(ir: ResumeIR, template: str | None = None) -> str:
    template = normalize_template(template)
    return _env.get_template(TEMPLATE_FILES[template]).render(r=ir)


def _esc(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _set_run_font(run, size: int, bold: bool = False, color: RGBColor | None = None) -> None:
    run.font.name = _CJK_FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), _CJK_FONT)


def _add_bottom_border(paragraph, color: RGBColor, width_pt: float) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = p_pr.makeelement(qn("w:pBdr"), {})
        p_pr.append(p_bdr)
    bottom = p_bdr.find(qn("w:bottom"))
    if bottom is None:
        bottom = p_bdr.makeelement(qn("w:bottom"), {})
        p_bdr.append(bottom)
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(int(round(width_pt * 8))))
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), str(color))


def _para(doc: Document, text: str, size: int = 10, bold: bool = False, color=None, align=None):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    run = p.add_run(text)
    _set_run_font(run, size, bold, color)
    p.paragraph_format.space_after = Pt(2)
    return p


def _bullet(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    _set_run_font(run, 10)
    p.paragraph_format.space_after = Pt(1)


def render_docx(ir: ResumeIR, path: Path, template: str | None = None) -> Path:
    template = normalize_template(template)
    accent = TEMPLATE_STYLES[template]["accent"]
    layout = TEMPLATE_LAYOUTS[template]
    heading_align = _DOCX_ALIGN[layout["heading"]]
    contact_align = _DOCX_ALIGN[layout["contact"]]
    section_color = accent if layout["accent_headings"] else None

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = _CJK_FONT
    style.font.size = Pt(10)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), _CJK_FONT)

    b = ir.basics
    header_last = _para(doc, b.name or "姓名", size=22, bold=True, color=accent,
                        align=heading_align)
    if b.title:
        header_last = _para(doc, b.title, size=12, color=RGBColor(0x44, 0x44, 0x44),
                            align=heading_align)
    contact = " · ".join(x for x in [b.phone, b.email, b.location, *(b.links or [])] if x)
    if contact:
        header_last = _para(doc, contact, size=9, color=RGBColor(0x66, 0x66, 0x66),
                            align=contact_align)
    if layout["rule_pt"]:
        _add_bottom_border(header_last, accent, layout["rule_pt"])

    if ir.summary:
        _para(doc, "个人简介", size=13, bold=True, color=section_color)
        _para(doc, ir.summary, size=10)

    if ir.experiences:
        _para(doc, "工作经历", size=13, bold=True, color=section_color)
        for e in ir.experiences:
            head = "｜".join(x for x in [e.company, e.role] if x)
            period = " - ".join(x for x in [e.start, e.end] if x)
            _para(doc, f"{head}    {period}".rstrip(), size=11, bold=True)
            for bl in e.bullets:
                _bullet(doc, bl.text)

    if ir.projects:
        _para(doc, "项目经历", size=13, bold=True, color=section_color)
        for p in ir.projects:
            head = "｜".join(x for x in [p.name, p.role] if x)
            _para(doc, head, size=11, bold=True)
            for bl in p.bullets:
                _bullet(doc, bl.text)

    if ir.educations:
        _para(doc, "教育背景", size=13, bold=True, color=section_color)
        for ed in ir.educations:
            period = " - ".join(x for x in [ed.start, ed.end] if x)
            line = "｜".join(x for x in [ed.school, ed.major, ed.degree] if x)
            _para(doc, f"{line}    {period}".rstrip(), size=10)

    if ir.skills:
        _para(doc, "专业技能", size=13, bold=True, color=section_color)
        for g in ir.skills:
            _para(doc, f"{g.name}：{'、'.join(g.items)}", size=10)

    doc.save(str(path))
    return path


def _docx_to_pdf_soffice(docx_path: Path, outdir: Path) -> Path:
    profile = outdir / f".lo_{uuid.uuid4().hex}"
    cmd = [
        settings.soffice_bin,
        "--headless",
        f"-env:UserInstallation=file://{profile}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(outdir),
        str(docx_path),
    ]
    subprocess.run(cmd, check=True, timeout=120, capture_output=True)
    pdf_path = outdir / (docx_path.stem + ".pdf")
    if not pdf_path.exists():
        raise RuntimeError("soffice 未能生成 PDF")
    return pdf_path


def render_pdf_reportlab(ir: ResumeIR, path: Path, template: str | None = None) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Table, TableStyle

    font = "STSong-Light"
    if font not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(font))

    template = normalize_template(template)
    accent = colors.HexColor(TEMPLATE_STYLES[template]["hex"])
    layout = TEMPLATE_LAYOUTS[template]
    pdf_align = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT}
    heading_align = pdf_align[layout["heading"]]
    contact_align = pdf_align[layout["contact"]]
    section_color = accent if layout["accent_headings"] else colors.black
    gray = colors.HexColor("#6B7280")
    body_color = colors.HexColor("#374151")

    st = {
        "name": ParagraphStyle("name", fontName=font, fontSize=22, leading=28, alignment=heading_align, textColor=accent, spaceAfter=3),
        "title": ParagraphStyle("title", fontName=font, fontSize=11, leading=16, alignment=heading_align, textColor=colors.HexColor("#4B5563"), spaceAfter=2),
        "contact": ParagraphStyle("contact", fontName=font, fontSize=9, leading=14, alignment=contact_align, textColor=gray, spaceAfter=4),
        "section": ParagraphStyle("section", fontName=font, fontSize=12.5, leading=18, textColor=section_color, spaceBefore=10, spaceAfter=3),
        "body": ParagraphStyle("body", fontName=font, fontSize=9.5, leading=15, textColor=body_color),
        "item": ParagraphStyle("item", fontName=font, fontSize=10.5, leading=15, textColor=colors.HexColor("#111827")),
        "period": ParagraphStyle("period", fontName=font, fontSize=9, leading=13, textColor=gray, alignment=TA_RIGHT),
        "bullet": ParagraphStyle("bullet", fontName=font, fontSize=9.5, leading=14.5, textColor=body_color, leftIndent=12, bulletIndent=2),
    }

    def head_row(left: str, right: str) -> Table:
        table = Table(
            [[Paragraph(_esc(left), st["item"]), Paragraph(_esc(right), st["period"])]],
            colWidths=[125 * mm, 53 * mm],
        )
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        return table

    story: list = []
    b = ir.basics
    story.append(Paragraph(_esc(b.name or "姓名"), st["name"]))
    if b.title:
        story.append(Paragraph(_esc(b.title), st["title"]))
    contact = " · ".join(x for x in [b.phone, b.email, b.location, *(b.links or [])] if x)
    if contact:
        story.append(Paragraph(_esc(contact), st["contact"]))
    if layout["rule_pt"]:
        story.append(HRFlowable(width="100%", thickness=layout["rule_pt"], color=accent, spaceBefore=2, spaceAfter=2))

    if ir.summary:
        story.append(Paragraph(_esc("个人简介"), st["section"]))
        story.append(Paragraph(_esc(ir.summary), st["body"]))

    if ir.experiences:
        story.append(Paragraph(_esc("工作经历"), st["section"]))
        for e in ir.experiences:
            story.append(head_row("｜".join(x for x in [e.company, e.role] if x), " - ".join(x for x in [e.start, e.end] if x)))
            for bl in e.bullets:
                story.append(Paragraph(_esc(bl.text), st["bullet"], bulletText="•"))

    if ir.projects:
        story.append(Paragraph(_esc("项目经历"), st["section"]))
        for p in ir.projects:
            story.append(head_row("｜".join(x for x in [p.name, p.role] if x), ""))
            for bl in p.bullets:
                story.append(Paragraph(_esc(bl.text), st["bullet"], bulletText="•"))

    if ir.educations:
        story.append(Paragraph(_esc("教育背景"), st["section"]))
        for ed in ir.educations:
            line = "｜".join(x for x in [ed.school, ed.major, ed.degree] if x)
            period = " - ".join(x for x in [ed.start, ed.end] if x)
            story.append(head_row(line, period))

    if ir.skills:
        story.append(Paragraph(_esc("专业技能"), st["section"]))
        for g in ir.skills:
            story.append(Paragraph(_esc(f"{g.name}：{'、'.join(g.items)}"), st["body"]))

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=b.name or "简历",
    )
    doc.build(story)
    return path


def _docx_to_pdf_reportlab(docx_path: Path, pdf_path: Path) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    from docx import Document as _Doc

    doc = _Doc(str(docx_path))
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    width, height = A4
    y = height - 50
    c.setFont("STSong-Light", 11)
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        for i in range(0, len(text), 42):
            if y < 50:
                c.showPage()
                c.setFont("STSong-Light", 11)
                y = height - 50
            c.drawString(45, y, text[i:i + 42])
            y -= 18
        y -= 4
    c.save()
    return pdf_path


def convert_to_pdf(docx_path: Path, outdir: Path, ir: ResumeIR | None = None, template: str | None = None) -> Path:
    pdf_path = outdir / (docx_path.stem + ".pdf")
    engines = [settings.pdf_engine] if settings.pdf_engine != "auto" else ["soffice", "reportlab"]
    last_err: Exception | None = None
    for engine in engines:
        try:
            if engine == "soffice":
                return _docx_to_pdf_soffice(docx_path, outdir)
            if ir is not None:
                return render_pdf_reportlab(ir, pdf_path, template)
            return _docx_to_pdf_reportlab(docx_path, pdf_path)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
    raise RuntimeError(f"PDF 生成失败：{last_err}")


def render_all(ir: ResumeIR, stem: str, template: str | None = None) -> dict[str, str]:
    template = normalize_template(template)
    outdir = settings.output_dir
    outdir.mkdir(parents=True, exist_ok=True)

    html_path = outdir / f"{stem}.html"
    html_path.write_text(render_html(ir, template), encoding="utf-8")

    docx_path = render_docx(ir, outdir / f"{stem}.docx", template)
    pdf_path = convert_to_pdf(docx_path, outdir, ir, template)

    return {
        "template": template,
        "html": html_path.name,
        "docx": docx_path.name,
        "pdf": pdf_path.name,
        "html_url": f"/files/{html_path.name}",
        "docx_url": f"/files/{docx_path.name}",
        "pdf_url": f"/files/{pdf_path.name}",
    }