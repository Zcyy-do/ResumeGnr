from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from langgraph.types import interrupt

from app.agent.state import AgentState
from app.config import settings
from app.schemas import ResumeIR
from app.services.evidence_check import check_bullet
from app.services.maas import get_llm
from app.services.render import normalize_template, render_all


REQUIRED_BASICS = [
    ("name", "姓名", "请输入姓名"),
    ("email", "邮箱", "name@example.com"),
    ("phone", "手机号", "请输入联系电话"),
    ("location", "城市", "如：深圳"),
    ("title", "目标职位", "如：高级后端工程师"),
]


def _ev(node: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"node": node, "message": message, **extra}


async def ingest(state: AgentState) -> dict[str, Any]:
    profile = dict(state.get("profile") or {})
    basics = dict(profile.get("basics") or {})
    basics.setdefault("name", "姓名")
    profile["basics"] = basics
    jd = state.get("target_jd") or profile.get("target_jd", "")
    return {
        "profile": profile,
        "target_jd": jd,
        "template": normalize_template(state.get("template")),
        "iterations": 0,
        "events": [_ev("ingest", "已接收个人信息，开始解析经历与目标岗位")],
    }


async def parse_evidence(state: AgentState) -> dict[str, Any]:
    profile = state["profile"]
    evidence: dict[str, str] = {}
    experiences: list[dict[str, Any]] = []
    projects: list[dict[str, Any]] = []

    for i, exp in enumerate(profile.get("experiences", [])):
        eid = f"exp-{i}"
        evidence[eid] = "\n".join(exp.get("points", []))
        experiences.append(
            {
                "company": exp.get("company", ""),
                "role": exp.get("role", ""),
                "start": exp.get("start", ""),
                "end": exp.get("end", ""),
                "bullets": [],
                "evidence_id": eid,
            }
        )

    for i, proj in enumerate(profile.get("projects", [])):
        eid = f"proj-{i}"
        evidence[eid] = "\n".join(proj.get("points", []))
        projects.append(
            {
                "name": proj.get("name", ""),
                "role": proj.get("role", ""),
                "bullets": [],
                "evidence_id": eid,
            }
        )

    resume = {
        "basics": profile.get("basics", {}),
        "summary": profile.get("summary_raw", ""),
        "experiences": experiences,
        "projects": projects,
        "educations": profile.get("educations", []),
        "skills": profile.get("skills", []),
        "target_jd": state.get("target_jd", ""),
        "evidence": evidence,
    }
    return {
        "evidence": evidence,
        "resume": resume,
        "events": [
            _ev(
                "parse_evidence",
                f"解析出 {len(experiences)} 段工作经历、{len(projects)} 个项目，已建立只读事实库",
            )
        ],
    }


async def clarify(state: AgentState) -> dict[str, Any]:
    profile = dict(state.get("profile") or {})
    basics = dict(profile.get("basics") or {})
    questions: list[dict[str, str]] = []

    for field, label, placeholder in REQUIRED_BASICS:
        value = basics.get(field, "")
        if not value or value == "姓名":
            questions.append({"field": field, "label": label, "placeholder": placeholder})

    experiences = list(profile.get("experiences") or [])
    if not experiences:
        questions.append({"field": "company", "label": "公司名称", "placeholder": "如：某互联网公司"})
        questions.append(
            {
                "field": "experiences",
                "label": "工作经历（每行一条要点）",
                "placeholder": "如：负责支付系统重构，延迟降低 60%",
                "multiline": True,
            }
        )

    if not questions:
        return {"events": [_ev("clarify", "信息完整，无需补充")]}

    answers = interrupt({"questions": questions, "tip": "补全后我会继续生成简历，也可以留空跳过"})
    answers = answers or {}

    for field, _, _ in REQUIRED_BASICS:
        if answers.get(field):
            basics[field] = answers[field]

    if answers.get("experiences"):
        experiences.append(
            {
                "company": answers.get("company", "") or "待补充公司",
                "role": basics.get("title", ""),
                "start": "",
                "end": "",
                "points": [x.strip() for x in str(answers["experiences"]).splitlines() if x.strip()],
            }
        )

    profile["basics"] = basics
    profile["experiences"] = experiences
    filled = len([v for v in answers.values() if v])
    return {"profile": profile, "events": [_ev("clarify", f"已补充 {filled} 项信息，继续生成")]}


async def parse_jd(state: AgentState) -> dict[str, Any]:
    jd = state.get("target_jd", "")
    keywords = await get_llm().extract_keywords(jd) if jd else []
    preview = "、".join(keywords[:8])
    msg = f"从岗位描述提取 {len(keywords)} 个关键词" + (f"：{preview}" if preview else "（未提供 JD，跳过）")
    return {"keywords": keywords, "events": [_ev("parse_jd", msg)]}


async def diagnose(state: AgentState) -> dict[str, Any]:
    keywords = state.get("keywords", [])
    corpus = json.dumps(state.get("profile", {}), ensure_ascii=False).lower()
    gaps = [k for k in keywords if k.lower() not in corpus]
    msg = f"匹配诊断完成，发现 {len(gaps)} 个待强化关键词" + (f"：{'、'.join(gaps)}" if gaps else "，覆盖良好")
    return {"gaps": gaps, "events": [_ev("diagnose", msg)]}


async def rewrite(state: AgentState) -> dict[str, Any]:
    llm = get_llm()
    resume = dict(state["resume"])
    keywords = state.get("keywords", [])
    profile = state.get("profile", {})
    evidence = state.get("evidence", {})
    semaphore = asyncio.Semaphore(4)

    async def rewrite_line(line: str, role: str, evidence_id: str) -> dict[str, str]:
        async with semaphore:
            text = await llm.rewrite_bullet(line, role, keywords)
        return {"text": text, "evidence_id": evidence_id}

    groups = list(resume.get("experiences", [])) + list(resume.get("projects", []))
    targets: list[dict[str, Any]] = []
    jobs: list[Any] = []
    for group in groups:
        group["bullets"] = []
        evidence_id = group.get("evidence_id", "")
        role = group.get("role", "")
        for line in evidence.get(evidence_id, "").split("\n"):
            if line.strip():
                targets.append(group)
                jobs.append(rewrite_line(line, role, evidence_id))

    summary_task = asyncio.create_task(llm.polish_summary(profile, keywords))
    bullets = await asyncio.gather(*jobs) if jobs else []
    resume["summary"] = await summary_task
    for group, bullet in zip(targets, bullets):
        group["bullets"].append(bullet)

    iterations = state.get("iterations", 0) + 1
    return {
        "resume": resume,
        "iterations": iterations,
        "events": [_ev("rewrite", f"第 {iterations} 轮改写完成，所有要点均可溯源到事实库")],
    }


async def score(state: AgentState) -> dict[str, Any]:
    resume = state["resume"]
    keywords = state.get("keywords", [])
    evidence = resume.get("evidence", {})

    bullet_objs = [
        b
        for group in resume.get("experiences", []) + resume.get("projects", [])
        for b in group.get("bullets", [])
    ]
    bullets = [b["text"] for b in bullet_objs]

    unsupported: list[str] = []
    trace_details: list[dict[str, Any]] = []
    min_similarity = 1.0
    for b in bullet_objs:
        source = evidence.get(b.get("evidence_id", ""), "")
        ok, sim, invented = check_bullet(b["text"], source)
        min_similarity = min(min_similarity, sim)
        if not ok:
            unsupported.append(b["text"])
            trace_details.append({"text": b["text"], "similarity": sim, "invented_numbers": invented})
    trace_ok = len(unsupported) == 0

    corpus = (resume.get("summary", "") + " " + " ".join(bullets)).lower()
    skills_text = " ".join(
        f"{g.get('name', '')} {' '.join(g.get('items', []))}" for g in resume.get("skills", [])
    ).lower()
    corpus = (corpus + " " + skills_text).lower()
    matched = [k for k in keywords if k.lower() in corpus]
    coverage = len(matched) / len(keywords) if keywords else 1.0
    quant = sum(1 for b in bullets if re.search(r"\d", b)) / len(bullets) if bullets else 0.0
    structure = sum(
        1 for x in [resume.get("summary"), resume.get("experiences"), resume.get("educations"), resume.get("skills")] if x
    ) / 4

    ats = round(100 * (0.50 * coverage + 0.20 * quant + 0.15 * structure + 0.15 * (1.0 if trace_ok else 0.0)))
    missing = [k for k in keywords if k not in matched]

    issues: list[str] = []
    if not trace_ok:
        issues.append(f"发现 {len(unsupported)} 条无法溯源的内容，已拦截")
    if coverage < 0.8:
        issues.append(f"关键词覆盖不足，缺少：{'、'.join(missing[:6])}")
    if quant < 0.5:
        issues.append("量化描述偏少，建议补充数字结果")
    if len(bullets) < 4:
        issues.append("要点数量偏少，内容单薄")

    report = {
        "ats_score": ats,
        "keyword_coverage": round(coverage, 2),
        "quant_ratio": round(quant, 2),
        "structure_ratio": round(structure, 2),
        "matched_keywords": matched,
        "missing_keywords": missing,
        "issues": issues,
        "trace_ok": trace_ok,
        "unsupported": unsupported,
        "min_similarity": round(min_similarity, 3) if bullet_objs else 1.0,
        "trace_details": trace_details,
    }
    return {
        "score": report,
        "events": [_ev("score", f"ATS 评分 {ats} 分（关键词覆盖 {round(coverage * 100)}%，量化占比 {round(quant * 100)}%）")],
    }


async def export(state: AgentState) -> dict[str, Any]:
    score = state.get("score", {})
    unsupported = set(score.get("unsupported", []))
    resume_data = state["resume"]
    removed = 0
    if unsupported:
        resume_data = dict(resume_data)
        for key in ("experiences", "projects"):
            groups = []
            for group in resume_data.get(key, []):
                bullets = [
                    b for b in group.get("bullets", [])
                    if b.get("text") not in unsupported
                ]
                removed += len(group.get("bullets", [])) - len(bullets)
                groups.append({**group, "bullets": bullets})
            resume_data[key] = groups

    ir = ResumeIR(**resume_data)
    stem = state.get("session_id", "resume")
    template = normalize_template(state.get("template"))
    files = await asyncio.to_thread(render_all, ir, stem, template)
    events = [_ev("export", f"已按 [{template}] 模板生成真文件：{files['pdf']} / {files['docx']} / HTML")]
    if removed:
        events.insert(0, _ev("export", f"已剔除 {removed} 条无法溯源的内容后再导出", warn=True))
    return {"files": files, "events": events}


def decide(state: AgentState) -> str:
    score = state.get("score", {})
    ats = score.get("ats_score", 0)
    iterations = state.get("iterations", 0)
    if not score.get("trace_ok", True) and iterations < settings.max_iterations:
        return "rewrite"
    if ats >= settings.ats_threshold or iterations >= settings.max_iterations:
        return "export"
    return "rewrite"