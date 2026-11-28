from __future__ import annotations

from pydantic import BaseModel, Field


class Basics(BaseModel):
    name: str = ""
    title: str = ""
    phone: str = ""
    email: str = ""
    location: str = ""
    links: list[str] = Field(default_factory=list)


class Bullet(BaseModel):
    text: str
    evidence_id: str = ""


class Experience(BaseModel):
    company: str = ""
    role: str = ""
    start: str = ""
    end: str = ""
    bullets: list[Bullet] = Field(default_factory=list)
    evidence_id: str = ""


class Project(BaseModel):
    name: str = ""
    role: str = ""
    bullets: list[Bullet] = Field(default_factory=list)
    evidence_id: str = ""


class Education(BaseModel):
    school: str = ""
    major: str = ""
    degree: str = ""
    start: str = ""
    end: str = ""


class SkillGroup(BaseModel):
    name: str = ""
    items: list[str] = Field(default_factory=list)


class ScoreReport(BaseModel):
    ats_score: int = 0
    keyword_coverage: float = 0.0
    quant_ratio: float = 0.0
    structure_ratio: float = 0.0
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    trace_ok: bool = True
    unsupported: list[str] = Field(default_factory=list)
    min_similarity: float = 1.0
    trace_details: list[dict] = Field(default_factory=list)


class ResumeIR(BaseModel):
    basics: Basics = Field(default_factory=Basics)
    summary: str = ""
    experiences: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    educations: list[Education] = Field(default_factory=list)
    skills: list[SkillGroup] = Field(default_factory=list)
    target_jd: str = ""
    evidence: dict[str, str] = Field(default_factory=dict)