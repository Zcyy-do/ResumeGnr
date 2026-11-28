from app.schemas import Basics, Bullet, Education, Experience, Project, ResumeIR, SkillGroup
from app.services.render import TEMPLATE_FILES, render_html, render_pdf_reportlab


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