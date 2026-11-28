from __future__ import annotations

import asyncio
import json

from app.agent.graph import get_agent_graph
from app.config import ROOT_DIR, settings
from app.services.maas import llm_mode

SAMPLE = ROOT_DIR / "samples" / "sample_profile.json"


async def main() -> None:
    profile = json.loads(SAMPLE.read_text(encoding="utf-8"))
    session_id = "demo_full"
    config = {"configurable": {"thread_id": session_id}}
    initial = {
        "session_id": session_id,
        "profile": profile,
        "target_jd": profile.get("target_jd", ""),
        "template": settings.default_template,
        "events": [],
        "iterations": 0,
    }
    graph = await get_agent_graph()
    result = await graph.ainvoke(initial, config)

    print(f"LLM 模式: {llm_mode()}")
    print("=" * 60)
    for event in result.get("events", []):
        print(f"[{event['node']}] {event['message']}")
    print("=" * 60)
    score = result.get("score", {})
    print(f"ATS: {score.get('ats_score')} | 覆盖: {score.get('keyword_coverage')} | 量化: {score.get('quant_ratio')} | 溯源: {score.get('trace_ok')}")
    for issue in score.get("issues", []):
        print(f"  ! {issue}")
    files = result.get("files", {})
    for key in ("pdf", "docx", "html"):
        print(f"{key:5}: {settings.output_dir / files[key] if files.get(key) else '-'}")


if __name__ == "__main__":
    asyncio.run(main())