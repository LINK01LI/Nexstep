"""Authority-inspired ATS template coverage: metadata, content parity, strict single-page A4 PDF."""

from __future__ import annotations

import base64
import re
import unicodedata
from pathlib import Path

from pypdf import PdfReader

from job_agent.master import (
    MasterBullet,
    MasterEducation,
    MasterExperience,
    MasterProfile,
    SkillItem,
)
from job_agent.stage2.pdf_render import (
    _template_css_override,
    get_resume_templates,
    normalize_template_id,
    render_resume_html,
    render_single_page_resume_pdf,
    should_include_demo_url,
)

TEMPLATE_ID = "ats_plain_single"
DEMO_URL = "https://demo.example.com/finance-showcase"
_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc\x60\x60\x60\x00\x00"
    b"\x00\x05\x00\x01\xa5\xf6E@\x00\x00\x00\x00IEND\xaeB\x60\x82"
)
_AVATAR_URI = "data:image/png;base64," + base64.b64encode(_PNG_1X1).decode("ascii")

_JOB = {
    "company": "示例集团财务共享中心",
    "title": "财务管理培训生",
    "cities": ["北京"],
    "job_type": "校招",
    "jd_text": "负责财务核算、报表编制与经营分析",
}


def _contact(*, with_avatar: bool) -> dict[str, str]:
    return {
        "name": "张示例",
        "phone": "138-0000-0000",
        "email": "demo.candidate@example.com",
        "city_intent": "北京",
        "demo_url": DEMO_URL,
        "political_status": "共青团员",
        "avatar_data_uri": _AVATAR_URI if with_avatar else "",
    }


def _demo_profile() -> MasterProfile:
    return MasterProfile(
        version_tag="demo-ats-v1",
        education=MasterEducation(
            school="示例财经大学",
            college="会计学院",
            major="会计学",
            degree="本科",
            period="2023.09 - 2027.06",
            graduation_year=2027,
            core_courses=["中级财务会计", "审计学", "财务管理", "管理会计", "税法", "经济法"],
        ),
        certifications=[
            "初级会计专业技术资格证书",
            "大学英语六级（CET-6）",
            "全国计算机等级考试二级（MS Office）",
        ],
        skills=[
            SkillItem(name="用友U8", level="熟练", category="ERP"),
            SkillItem(name="金蝶EAS", level="熟练", category="ERP"),
            SkillItem(name="审计底稿编制", level="熟练", category="审计"),
            SkillItem(name="内控测试", level="熟悉", category="审计"),
            SkillItem(name="Excel", level="熟练", category="数据"),
            SkillItem(name="SQL", level="熟练", category="数据"),
            SkillItem(name="Power BI", level="熟悉", category="数据"),
            SkillItem(name="Python", level="熟练", category="自动化"),
            SkillItem(name="影刀RPA", level="熟悉", category="自动化"),
        ],
        experiences=[
            MasterExperience(
                id="exp_intern",
                category="internship",
                organization="示例会计师事务所",
                role="审计助理实习生",
                period="2025.07 - 2025.10",
                bullets=[
                    MasterBullet(id="b_i1", text="【底稿核对】使用 Excel 与用友U8 完成 120 份审计底稿核对，准确率 100%。"),
                    MasterBullet(id="b_i2", text="【函证跟进】协助发出并回收 35 份银行询证函，逐项登记差异并跟进回函。"),
                    MasterBullet(id="b_i3", text="【数据分析】使用 Python 清洗 3 家客户往来数据，输出 2 份分析报告。"),
                ],
            ),
            MasterExperience(
                id="exp_project",
                category="project",
                organization="财务共享服务中心实训系统",
                role="项目负责人",
                period="2025.03 - 2025.06",
                bullets=[
                    MasterBullet(id="b_p1", text="【系统搭建】使用 Python 与 SQL 搭建费用报销审批原型，覆盖 5 类业务单据。"),
                    MasterBullet(id="b_p2", text="【流程优化】梳理 12 个报销节点，输出 1 份流程优化说明。"),
                    MasterBullet(id="b_p3", text="【在线演示】完成 1 次系统演示并记录 8 条改进建议。"),
                ],
            ),
            MasterExperience(
                id="exp_train",
                category="training",
                organization="校内 ERP 沙盘实训",
                role="数据分析组",
                period="2025.09 - 2025.11",
                bullets=[
                    MasterBullet(id="b_t1", text="【沙盘模拟】使用金蝶EAS 完成 4 个季度的成本核算与经营分析。"),
                    MasterBullet(id="b_t2", text="【成果汇报】整理 1 份经营分析报告并进行课堂汇报。"),
                ],
            ),
        ],
        demo_url=DEMO_URL,
    )


def _tailored(profile: MasterProfile) -> dict[str, object]:
    return {
        "summary": "",
        "selected": [
            {"id": bullet.id, "rewritten": bullet.text}
            for exp in profile.experiences
            for bullet in exp.bullets
        ],
        "source": "user_saved",
    }


def test_ats_template_metadata_is_objective_and_disclaims_endorsement() -> None:
    templates = get_resume_templates()
    assert [t["id"] for t in templates].count(TEMPLATE_ID) == 1
    meta = next(t for t in templates if t["id"] == TEMPLATE_ID)

    assert meta["name"] == "底稿蓝 · 财会 ATS 单栏"
    assert meta["layout"] == "single_column_ats_plain"
    assert meta["accent_hex"] == "#17324D"
    assert "Harvard" in meta["style_note"]
    assert "careerservices.fas.harvard.edu/resources/create-a-strong-resume" in meta["style_note"]
    assert "USC Career Center" in meta["style_note"]
    assert "UCLA Career Center" in meta["style_note"]
    assert "SDSU Career Services" in meta["style_note"]
    assert "Greenhouse Support" in meta["style_note"]
    assert "#17324D" in meta["style_note"]
    assert "独立实现" in meta["style_note"]

    blob = " ".join(str(meta.get(key, "")) for key in ("name", "tagline", "best_for", "style_note"))
    # Never present the template as an official / authorized university template.
    assert "官方" not in blob
    assert "授权" not in blob

    assert normalize_template_id(TEMPLATE_ID) == TEMPLATE_ID
    assert normalize_template_id("  ATS_PLAIN_SINGLE  ") == TEMPLATE_ID


def test_ats_template_css_is_plain_single_column_without_colour_or_two_column_grid() -> None:
    css = _template_css_override(TEMPLATE_ID)

    assert "/* Template: ats_plain_single" in css
    assert ".top-stripe { display: none !important; }" in css
    assert "grid-template-columns" not in css
    assert "linear-gradient" not in css
    assert ".obsidian-sidebar" not in css
    assert "list-style: disc !important" in css
    assert ".bullet-list li::before { display: none !important; }" in css
    assert ".photo-frame { display: none" not in css
    assert "padding: 16mm 16mm 16mm 16mm !important;" in css
    assert "font-size: 10.5pt !important;" in css
    assert "border-top: 2px solid #17324D !important;" in css

    colours = set(re.findall(r"#[0-9A-Fa-f]{6}", css))
    assert colours <= {"#17324D", "#111827", "#374151", "#4B5563", "#FFFFFF"}


def test_ats_template_html_keeps_demo_url_skill_groups_certs_projects_and_optional_photo() -> None:
    profile = _demo_profile()
    tailored = _tailored(profile)
    assert should_include_demo_url(_JOB) is True

    html_default = render_resume_html(
        profile=profile,
        tailored=tailored,
        job=_JOB,
        contact=_contact(with_avatar=True),
        template_id=TEMPLATE_ID,
    )
    html_photo_opt_in = render_resume_html(
        profile=profile,
        tailored=tailored,
        job=_JOB,
        contact=_contact(with_avatar=True),
        template_id=TEMPLATE_ID,
        show_photo=True,
    )
    html_photo_no_avatar = render_resume_html(
        profile=profile,
        tailored=tailored,
        job=_JOB,
        contact=_contact(with_avatar=False),
        template_id=TEMPLATE_ID,
        show_photo=True,
    )
    html_other_template = render_resume_html(
        profile=profile,
        tailored=tailored,
        job=_JOB,
        contact=_contact(with_avatar=True),
        template_id="executive_classic",
    )

    assert "/* Template: ats_plain_single" in html_default
    assert "obsidian-layout" not in html_default
    for expected in [
        "张示例",
        "138-0000-0000",
        "demo.candidate@example.com",
        DEMO_URL,
        "初级会计专业技术资格证书",
        "大学英语六级（CET-6）",
        "示例财经大学",
        "会计学",
        "主修核心课程",
        "示例会计师事务所",
        "财务共享服务中心实训系统",
        "校内 ERP 沙盘实训",
        "财税与ERP系统：",
        "审计与内控：",
        "数据与分析：",
        "AI与自动化工具：",
        "用友U8",
        "Excel",
        "Python",
        "实习经历",
        "项目与实训经历",
        "专业技能与综合素养",
    ]:
        assert expected in html_default, expected

    # demo_url must remain in both the contact area and the project entry.
    assert html_default.count(DEMO_URL) >= 2
    # Photo is hidden by default in the ATS template (even when an avatar exists) and never
    # leaves a placeholder; it can be opted in explicitly, and other templates keep their
    # existing optional-photo behaviour.
    assert '<div class="photo-frame">' not in html_default
    assert "<img" not in html_default
    assert '<div class="photo-frame"><img src="data:image/png;base64,' in html_photo_opt_in
    assert '<div class="photo-frame">' not in html_photo_no_avatar
    assert "<img" not in html_photo_no_avatar
    assert '<div class="photo-frame"><img src="data:image/png;base64,' in html_other_template


def test_ats_template_renders_strict_single_a4_page_with_demo_data(tmp_path: Path) -> None:
    profile = _demo_profile()
    out_pdf = tmp_path / "ats_demo.pdf"

    meta = render_single_page_resume_pdf(
        profile=profile,
        tailored=_tailored(profile),
        job=_JOB,
        output_pdf_path=out_pdf,
        contact=_contact(with_avatar=True),
        template_id=TEMPLATE_ID,
    )

    assert meta["page_count"] == 1
    assert meta["scroll_height_px"] <= 1118
    assert meta["selected_bullets_rendered"] >= 5
    assert out_pdf.exists()

    reader = PdfReader(str(out_pdf))
    assert len(reader.pages) == 1
    box = reader.pages[0].mediabox
    assert abs(float(box.width) - 595.28) < 2
    assert abs(float(box.height) - 841.89) < 2
    extracted = unicodedata.normalize("NFKC", reader.pages[0].extract_text() or "")
    for expected in [
        "张示例",
        "示例财经大学",
        "会计学",
        "初级会计专业技术资格证书",
        "用友",
        "finance-showcase",
        "财务共享服务中心实训系统",
    ]:
        assert expected in extracted, expected

    html_out = out_pdf.with_suffix(".html").read_text(encoding="utf-8")
    assert "/* Template: ats_plain_single" in html_out
    assert "https://demo.example.com/finance-showcase" in html_out
    assert '<div class="photo-frame">' not in html_out
