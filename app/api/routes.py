from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel

from app import store
from app.agent.graph import get_agent_graph
from app.config import ROOT_DIR, settings, signed_file_url
from app.services.compare import compare_resumes
from app.services.crypto import mask_email, mask_phone
from app.services.maas import get_llm, llm_last_error, llm_mode, maas_configured
from app.services.parser import ParseError, extract_text
from app.services.render import TEMPLATE_FILES, normalize_template

def require_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    if settings.auth_token and x_api_key != settings.auth_token:
        raise HTTPException(status_code=401, detail="invalid api key")


router = APIRouter(dependencies=[Depends(require_key)])
SAMPLE = ROOT_DIR / "samples" / "sample_profile.json"


async def _db(fn, *args, **kwargs):
    return await asyncio.to_thread(fn, *args, **kwargs)


class ChatRequest(BaseModel):
    profile: dict[str, Any] | None = None
    target_jd: str | None = None
    template: str | None = None
    message: str | None = None


class ResumeRequest(BaseModel):
    session_id: str
    answers: dict[str, str] = {}


class ProfileExtractRequest(BaseModel):
    text: str
    base: dict[str, Any] | None = None


class ProfileImportRequest(BaseModel):
    profile: dict[str, Any]


class ApplicationCreate(BaseModel):
    version_id: str = ""
    company: str
    position: str
    status: str = "已投递"
    note: str = ""


class ApplicationUpdate(BaseModel):
    status: str | None = None
    note: str | None = None


def _load_profile(payload: ChatRequest) -> dict[str, Any]:
    if payload.profile:
        return payload.profile
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def _sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _signed_files(files: dict[str, Any] | None) -> dict[str, Any] | None:
    if not files:
        return files
    result = dict(files)
    for key in ("html_url", "docx_url", "pdf_url"):
        url = result.get(key)
        if not url:
            continue
        name = url.split("?", 1)[0].rsplit("/", 1)[-1]
        result[key] = signed_file_url(name)
    return result


def _config(session_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": session_id}}


def _extract_interrupt(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    interrupts = snapshot.get("__interrupt__")
    if not interrupts:
        return None
    first = interrupts[0]
    value = getattr(first, "value", first)
    return value if isinstance(value, dict) else {"questions": []}


def _save_version(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    profile = snapshot.get("profile")
    resume = snapshot.get("resume")
    files = snapshot.get("files")
    if not profile or not resume or not files or not files.get("pdf"):
        return None
    return store.create_version(
        profile=profile,
        target_jd=snapshot.get("target_jd", ""),
        template=snapshot.get("template", "modern"),
        score=snapshot.get("score", {}),
        files=files,
        resume=resume,
        session_id=snapshot.get("session_id", ""),
    )


async def _stream(graph_input: Any, session_id: str):
    snapshot: dict[str, Any] = {}
    try:
        graph = await get_agent_graph()
        async for snapshot in graph.astream(graph_input, _config(session_id), stream_mode="values"):
            intr = _extract_interrupt(snapshot)
            base = {
                "session_id": session_id,
                "events": snapshot.get("events", []),
                "score": snapshot.get("score"),
                "files": _signed_files(snapshot.get("files")),
            }
            if intr is not None:
                yield _sse(
                    {
                        **base,
                        "done": False,
                        "interrupted": True,
                        "questions": intr.get("questions", []),
                        "tip": intr.get("tip", ""),
                    }
                )
                return
            yield _sse({**base, "done": False, "interrupted": False, "iterations": snapshot.get("iterations", 0)})
        version = await _db(_save_version, snapshot)
        yield _sse({
            **base,
            "done": True,
            "interrupted": False,
            "llm_mode": llm_mode(),
            "llm_error": llm_last_error(),
            "version": version,
        })
    except Exception as exc:  # noqa: BLE001
        yield _sse(
            {
                "done": True,
                "interrupted": False,
                "error": str(exc),
                "events": snapshot.get("events", []),
                "session_id": session_id,
            }
        )


@router.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "llm_mode": llm_mode(),
        "llm_error": llm_last_error(),
        "maas_configured": maas_configured(),
        "pdf_engine": settings.pdf_engine,
        "templates": list(TEMPLATE_FILES),
        "auth_enabled": bool(settings.auth_token),
        "versions": len(await _db(store.list_versions, limit=1000)),
        "applications": len(await _db(store.list_applications)),
        "profiles": len(await _db(store.list_profiles)),
    }


@router.get("/llm/probe")
async def llm_probe() -> dict[str, Any]:
    ok, detail = await get_llm().probe()
    return {"mode": llm_mode(), "configured": maas_configured(), "ok": ok, "detail": detail}


@router.get("/demo/profile")
async def demo_profile() -> dict[str, Any]:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


@router.post("/profile/extract")
async def profile_extract(payload: ProfileExtractRequest) -> dict[str, Any]:
    text = (payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text required")
    profile = await get_llm().extract_profile(text, payload.base)
    basics = profile.get("basics") or {}
    missing = [
        label
        for field, label in (("name", "姓名"), ("email", "邮箱"), ("phone", "手机号"))
        if not basics.get(field)
    ]
    if not profile.get("experiences"):
        missing.append("工作经历")
    message = "已从你的描述中整理出资料" + ("，还需要补充：" + "、".join(missing) if missing else "，可以直接生成简历了")
    return {"profile": profile, "missing": missing, "message": message, "mode": llm_mode()}


@router.post("/resume/upload")
async def resume_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    data = await file.read()
    try:
        text = extract_text(file.filename or "", data)
    except ParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"filename": file.filename, "text": text, "chars": len(text), "lines": text.count("\n") + 1}


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest):
    profile = _load_profile(payload)
    jd = payload.target_jd or profile.get("target_jd", "")
    session_id = f"resume_{uuid.uuid4().hex[:12]}"
    initial: dict[str, Any] = {
        "session_id": session_id,
        "profile": profile,
        "target_jd": jd,
        "template": normalize_template(payload.template),
        "events": [],
        "iterations": 0,
    }
    return StreamingResponse(_stream(initial, session_id), media_type="text/event-stream")


@router.post("/chat/resume")
async def chat_resume(payload: ResumeRequest):
    if not payload.session_id:
        raise HTTPException(status_code=400, detail="session_id required")
    return StreamingResponse(
        _stream(Command(resume=payload.answers), payload.session_id), media_type="text/event-stream"
    )


@router.get("/profiles")
async def list_profiles() -> dict[str, Any]:
    profiles = await _db(store.list_profiles)
    for profile in profiles:
        profile.pop("snapshot", None)
        profile["email"] = mask_email(profile.get("email", ""))
        profile["phone"] = mask_phone(profile.get("phone", ""))
    return {"profiles": profiles}


@router.get("/profiles/{pid}/export")
async def export_profile(pid: str) -> dict[str, Any]:
    profile = await _db(store.get_profile, pid)
    if not profile or not profile.get("snapshot"):
        raise HTTPException(status_code=404, detail="profile not found")
    return {"id": pid, "name": profile.get("name", ""), "profile": profile["snapshot"]}


@router.post("/profiles/import")
async def import_profile(payload: ProfileImportRequest) -> dict[str, Any]:
    profile = payload.profile
    if not isinstance(profile, dict) or not isinstance(profile.get("basics"), dict):
        raise HTTPException(status_code=400, detail="invalid profile")
    pid = store.profile_key(profile)
    await _db(store.upsert_profile, profile, pid)
    return {"id": pid, "name": (profile.get("basics") or {}).get("name", "")}


@router.get("/versions/compare")
async def compare_versions(left: str, right: str) -> dict[str, Any]:
    left_version = await _db(store.get_version, left)
    right_version = await _db(store.get_version, right)
    if not left_version or not right_version:
        raise HTTPException(status_code=404, detail="version not found")
    left_score = left_version.get("score") or {}
    right_score = right_version.get("score") or {}
    return {
        "left": {
            "id": left_version["id"],
            "name": left_version.get("profile_name"),
            "template": left_version.get("template"),
            "ats_score": left_score.get("ats_score", 0),
            "created_at": left_version.get("created_at"),
        },
        "right": {
            "id": right_version["id"],
            "name": right_version.get("profile_name"),
            "template": right_version.get("template"),
            "ats_score": right_score.get("ats_score", 0),
            "created_at": right_version.get("created_at"),
        },
        "score_delta": int(right_score.get("ats_score", 0)) - int(left_score.get("ats_score", 0)),
        "diff": compare_resumes(left_version.get("resume") or {}, right_version.get("resume") or {}),
    }


@router.get("/versions")
async def list_versions(profile_id: str | None = None, limit: int = 50) -> dict[str, Any]:
    versions = await _db(store.list_versions, profile_id, min(limit, 200))
    for version in versions:
        version["files"] = _signed_files(version.get("files"))
    return {"versions": versions}


@router.get("/versions/{vid}")
async def get_version(vid: str) -> dict[str, Any]:
    version = await _db(store.get_version, vid)
    if not version:
        raise HTTPException(status_code=404, detail="version not found")
    version["files"] = _signed_files(version.get("files"))
    return version


@router.delete("/versions/{vid}")
async def delete_version(vid: str) -> dict[str, Any]:
    version = await _db(store.get_version, vid)
    if not version:
        raise HTTPException(status_code=404, detail="version not found")
    await _db(store.delete_version, vid)
    removed: list[str] = []
    files = version.get("files") or {}
    for key in ("html", "docx", "pdf"):
        name = files.get(key)
        if not name:
            continue
        path = settings.output_dir / Path(name).name
        if path.exists():
            path.unlink()
            removed.append(path.name)
    return {"deleted": vid, "files_removed": removed}


@router.post("/applications")
async def create_application(payload: ApplicationCreate) -> dict[str, Any]:
    return await _db(
        store.create_application,
        payload.version_id, payload.company, payload.position, payload.status, payload.note,
    )


@router.get("/applications")
async def list_applications() -> dict[str, Any]:
    return {"applications": await _db(store.list_applications)}


@router.patch("/applications/{aid}")
async def update_application(aid: str, payload: ApplicationUpdate) -> dict[str, Any]:
    updated = await _db(store.update_application, aid, payload.status, payload.note)
    if not updated:
        raise HTTPException(status_code=404, detail="application not found")
    return updated


@router.delete("/applications/{aid}")
async def delete_application(aid: str) -> dict[str, Any]:
    if not await _db(store.delete_application, aid):
        raise HTTPException(status_code=404, detail="application not found")
    return {"deleted": aid}