from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Protocol

import httpx

from app.config import settings


KNOWN_SKILLS = [
    "Java", "Python", "Go", "C++", "TypeScript", "JavaScript", "SQL",
    "Spring Boot", "Spring Cloud", "Django", "FastAPI", "Node.js",
    "MySQL", "PostgreSQL", "Redis", "Kafka", "RabbitMQ", "RocketMQ", "Elasticsearch",
    "Nacos", "Dubbo", "MyBatis", "gRPC", "Nginx", "Linux", "Git",
    "Docker", "Kubernetes", "K8s", "Jenkins", "Prometheus", "Grafana",
    "微服务", "分布式", "高并发", "高可用", "性能优化", "架构设计",
    "消息队列", "DevOps", "CI/CD", "机器学习", "深度学习",
]


def _hit(text: str, kw: str) -> bool:
    pattern = rf"(?<![A-Za-z0-9+#]){re.escape(kw)}(?![A-Za-z0-9+#])"
    return re.search(pattern, text, re.I) is not None


PROFILE_SCHEMA = {
    "basics": {"name": "", "title": "", "phone": "", "email": "", "location": "", "links": []},
    "years": 0,
    "summary_raw": "",
    "experiences": [{"company": "", "role": "", "start": "", "end": "", "points": [""]}],
    "projects": [{"name": "", "role": "", "points": [""]}],
    "educations": [{"school": "", "major": "", "degree": "", "start": "", "end": ""}],
    "skills": [{"name": "", "items": [""]}],
}


class LLMClient(Protocol):
    async def probe(self) -> tuple[bool, str]: ...

    async def extract_keywords(self, jd: str) -> list[str]: ...

    async def rewrite_bullet(self, raw: str, role: str, keywords: list[str]) -> str: ...

    async def polish_summary(self, profile: dict, keywords: list[str]) -> str: ...

    async def extract_profile(self, text: str, base: dict | None = None) -> dict: ...


class MaasClient:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            base_url=settings.maas_base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {settings.maas_api_key}"},
            timeout=settings.maas_timeout,
        )

    async def _chat(
        self,
        prompt: str,
        system: str = "你是资深简历顾问，只基于事实改写，不得编造。",
        json_mode: bool = False,
    ) -> str:
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                payload: dict[str, Any] = {
                    "model": settings.maas_model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.3,
                }
                if json_mode:
                    payload["response_format"] = {"type": "json_object"}
                resp = await self._client.post(settings.maas_path, json=payload)
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if attempt == 0:
                    await asyncio.sleep(0.6)
        raise RuntimeError(f"MaaS 调用失败：{last_err}")

    async def probe(self) -> tuple[bool, str]:
        try:
            text = await self._chat("只回复 OK", system="只回复 OK")
            return True, text.strip()[:60]
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)

    async def _json_completion(self, prompt: str) -> Any:
        system = "你只输出合法 JSON，不要解释。"
        try:
            raw = await self._chat(prompt, system=system, json_mode=True)
        except Exception:  # noqa: BLE001
            raw = await self._chat(prompt, system=system)
        match = re.search(r"\{.*\}|\[.*\]", raw, re.S)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except Exception:
            return None
        if isinstance(data, dict):
            for key in ("profile", "keywords", "items", "data"):
                if key in data:
                    return data[key]
        return data

    async def extract_keywords(self, jd: str) -> list[str]:
        data = await self._json_completion(
            f"从下面的招聘描述中提取 8-15 个核心技能关键词，"
            f"只返回 JSON 对象，格式 {{\"keywords\":[\"技能1\",\"技能2\"]}}：\n{jd}"
        )
        return [str(x) for x in data] if isinstance(data, list) else []

    async def rewrite_bullet(self, raw: str, role: str, keywords: list[str]) -> str:
        return await self._chat(
            f"岗位：{role}\n关键词：{', '.join(keywords)}\n把这条经历改写成一条精炼的简历要点，"
            f"保留原始数字与事实，不得新增信息，只输出一句话：\n{raw}"
        )

    async def polish_summary(self, profile: dict, keywords: list[str]) -> str:
        return await self._chat(
            f"基于以下真实资料写 2 句个人简介，不得编造，突出与关键词的相关性：\n"
            f"{json.dumps(profile, ensure_ascii=False)}\n关键词：{', '.join(keywords)}"
        )

    async def extract_profile(self, text: str, base: dict | None = None) -> dict:
        prompt = (
            "从下面的自我介绍中抽取简历结构化信息，只输出 JSON，字段结构参考如下，"
            "不得编造未提及的内容，缺失字段留空：\n"
            f"{json.dumps(PROFILE_SCHEMA, ensure_ascii=False)}\n\n自我介绍：\n{text}"
        )
        data = await self._json_completion(prompt)
        if not isinstance(data, dict):
            data = {}
        if base:
            merged = json.loads(json.dumps(base, ensure_ascii=False))
            merged.update({k: v for k, v in data.items() if v})
            return merged
        return data


class MockClient:
    async def probe(self) -> tuple[bool, str]:
        return True, "mock"

    async def extract_keywords(self, jd: str) -> list[str]:
        found = [s for s in KNOWN_SKILLS if _hit(jd, s)]
        if not found:
            found = re.findall(r"[A-Za-z][A-Za-z0-9.+#-]{1,}", jd)
            found = list(dict.fromkeys(found))[:10]
        return found[:15]

    async def rewrite_bullet(self, raw: str, role: str, keywords: list[str]) -> str:
        text = raw.strip().rstrip("。；;.")
        for weak, strong in (("负责", "主导"), ("参与了", "参与"), ("做了", "完成")):
            if text.startswith(weak):
                text = strong + text[len(weak):]
                break
        text = re.sub(r"\s+", " ", text)
        return text + "。"

    async def polish_summary(self, profile: dict, keywords: list[str]) -> str:
        title = profile.get("title") or (profile.get("basics") or {}).get("title") or "工程师"
        years = profile.get("years", "")
        top = "、".join(keywords[:3]) if keywords else "核心业务"
        exp = f"{years} 年" if years else ""
        return f"{exp}{title}，专注 {top} 等方向，具备从需求到落地的完整交付经验。"

    async def extract_profile(self, text: str, base: dict | None = None) -> dict:
        profile = json.loads(json.dumps(base or {}, ensure_ascii=False))
        basics = dict(profile.get("basics") or {})

        match = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
        if match:
            basics["email"] = match.group(0)
        match = re.search(r"1[3-9]\d{9}", text)
        if match:
            basics["phone"] = match.group(0)
        match = re.search(r"(?:我叫|姓名\s*[:：])\s*([\u4e00-\u9fff]{2,4})", text)
        if match:
            basics["name"] = match.group(1)
        match = re.search(r"(?:目标职位|求职意向|应聘)\s*[:：]?\s*(?:是)?\s*([^\s，。,；;]+)", text)
        if match:
            basics["title"] = match.group(1)
        match = re.search(
            r"(?:城市|所在地|居住地|现居|在)\s*[:：]?\s*(北京|上海|广州|深圳|杭州|成都|武汉|南京|西安|苏州|天津|重庆|长沙|郑州|青岛|厦门|合肥|福州|济南|大连|宁波)",
            text,
        )
        if match:
            basics["location"] = match.group(1)
        match = re.search(r"(\d{1,2})\s*年[^，。,；;\n]{0,6}经验", text)
        if match:
            profile["years"] = int(match.group(1))
        links = re.findall(
            r"(?:https?://)?(?:www\.)?(?:github|gitlab|linkedin)\.com/[^\s，。；]+",
            text,
            re.I,
        )
        if links:
            basics["links"] = [x.rstrip(".,;，。；") for x in dict.fromkeys(links)]

        lines = [line.strip(" \t-•·。；;") for line in text.splitlines() if line.strip()]
        section_map = {
            "教育背景": "education",
            "工作经历": "experience",
            "项目经历": "project",
            "技能": "skill",
        }
        sections: dict[str, list[str]] = {}
        current = "intro"
        for line in lines:
            parts = re.split(r"[：:]", line, 1)
            key = parts[0].strip()
            if key in section_map:
                current = section_map[key]
                if len(parts) > 1 and parts[1].strip():
                    sections.setdefault(current, []).append(
                        parts[1].strip(" ，,。；;")
                    )
                continue
            sections.setdefault(current, []).append(line)

        intro = sections.get("intro", [])
        if intro:
            profile["summary_raw"] = intro[0][:80]

        def split_points(value: str) -> list[str]:
            parts = [p.strip(" ，,。；;") for p in re.split(r"[。；;]", value)]
            return [p for p in parts if p] or [value.strip()]

        education_lines = sections.get("education", [])
        if education_lines:
            educations = []
            for line in education_lines:
                years = re.findall(r"((?:19|20)\d{2})\s*年", line)
                start, end = (years[0], years[1]) if len(years) >= 2 else (years[0] if years else "", "")
                school_m = re.search(r"在([\u4e00-\u9fffA-Za-z0-9]{2,20}?(?:大学|学院|学校))", line)
                degree_m = re.search(r"(本科|硕士|博士|专科)", line)
                major_m = re.search(r"读(.+?)(?:本科|硕士|博士|专科)?$", line)
                educations.append(
                    {
                        "school": school_m.group(1) if school_m else "",
                        "major": major_m.group(1).strip(" 。；;") if major_m else "",
                        "degree": degree_m.group(1) if degree_m else "",
                        "start": start,
                        "end": end,
                    }
                )
            profile["educations"] = educations

        match = re.search(r"(?:公司|单位)\s*[:：]?\s*([^\s，。,；;]{2,20})", text)
        company = match.group(1) if match else ""

        experience_lines = sections.get("experience", [])
        if experience_lines:
            experiences = []
            for line in experience_lines:
                years = re.findall(r"((?:19|20)\d{2})\s*年", line)
                if any(word in line for word in ("至今", "现在", "当前")):
                    start, end = (years[0] if years else ""), "至今"
                elif len(years) >= 2:
                    start, end = years[0], years[1]
                else:
                    start, end = (years[0] if years else ""), ""
                role_m = re.search(
                    r"在([\u4e00-\u9fffA-Za-z0-9]{2,20}?(?:科技|网络|公司|集团|银行|研究院|中心|有限公司|互联网公司))担任([^，,。；;]{2,20})",
                    line,
                )
                if role_m:
                    exp_company, role = role_m.group(1), role_m.group(2).strip()
                else:
                    exp_company, role = company or "待补充公司", basics.get("title", "")
                experiences.append(
                    {
                        "company": exp_company,
                        "role": role,
                        "start": start,
                        "end": end,
                        "points": split_points(line),
                    }
                )
            profile["experiences"] = experiences
        else:
            action_re = re.compile(
                r"负责|主导|参与|开发|重构|优化|搭建|设计|提升|降低|落地|上线|维护|完成|支撑|保障"
            )
            exp_lines = [line for line in lines if action_re.search(line)]
            if exp_lines:
                profile["experiences"] = [
                    {
                        "company": company or "待补充公司",
                        "role": basics.get("title", ""),
                        "start": "",
                        "end": "",
                        "points": exp_lines,
                    }
                ]

        project_lines = sections.get("project", [])
        if project_lines:
            projects = []
            for line in project_lines:
                name_m = re.search(
                    r"(?:主导|参与|负责|开发|搭建)\s*([^\s，。；]{2,20}(?:改造|系统|网关|平台|项目|服务|链路))",
                    line,
                )
                projects.append(
                    {
                        "name": name_m.group(1) if name_m else "项目经历",
                        "role": "主导" if "主导" in line else "",
                        "points": split_points(line),
                    }
                )
            profile["projects"] = projects

        skill_lines = sections.get("skill", [])
        if skill_lines:
            skills = []
            for line in skill_lines:
                if "：" in line or ":" in line:
                    name, rest = re.split(r"[：:]", line, 1)
                else:
                    name, rest = "技能", line
                items = [item.strip() for item in re.split(r"[、,，/|]", rest) if item.strip()]
                if items:
                    skills.append({"name": name.strip(), "items": items})
            if skills:
                profile["skills"] = skills

        profile["basics"] = basics
        return profile


class FallbackClient:
    def __init__(self, primary: LLMClient, fallback: LLMClient) -> None:
        self._primary = primary
        self._fallback = fallback
        self.last_error: str | None = None

    async def probe(self) -> tuple[bool, str]:
        return await self._primary.probe()

    async def _call(self, name: str, *args: Any) -> Any:
        try:
            return await getattr(self._primary, name)(*args)
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            return await getattr(self._fallback, name)(*args)

    async def extract_keywords(self, jd: str) -> list[str]:
        return await self._call("extract_keywords", jd)

    async def rewrite_bullet(self, raw: str, role: str, keywords: list[str]) -> str:
        return await self._call("rewrite_bullet", raw, role, keywords)

    async def polish_summary(self, profile: dict, keywords: list[str]) -> str:
        return await self._call("polish_summary", profile, keywords)

    async def extract_profile(self, text: str, base: dict | None = None) -> dict:
        return await self._call("extract_profile", text, base)


_llm: LLMClient | None = None


def maas_configured() -> bool:
    return bool(settings.maas_base_url and settings.maas_api_key)


def get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = FallbackClient(MaasClient(), MockClient()) if maas_configured() else MockClient()
    return _llm


def llm_mode() -> str:
    return "maas" if maas_configured() else "mock"


def llm_last_error() -> str:
    return getattr(get_llm(), "last_error", "") or ""