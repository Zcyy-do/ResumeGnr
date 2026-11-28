from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict, total=False):
    session_id: str
    profile: dict[str, Any]
    target_jd: str
    evidence: dict[str, str]
    resume: dict[str, Any]
    gaps: list[str]
    keywords: list[str]
    template: str
    score: dict[str, Any]
    files: dict[str, str]
    iterations: int
    events: Annotated[list[dict[str, Any]], operator.add]