from __future__ import annotations

import asyncio
import json
import mimetypes
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import store
from app.api.routes import router
from app.config import ROOT_DIR, settings, verify_file_signature

app = FastAPI(title="Resume Agent · M4", version="0.5.0")

_RATE_LIMIT = 120
_RATE_WINDOW = 60


@app.middleware("http")
async def rate_limit(request, call_next):
    ip = request.client.host if request.client else "unknown"
    allowed = await asyncio.to_thread(store.rate_allow, ip, _RATE_LIMIT, _RATE_WINDOW)
    if not allowed:
        return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
    return await call_next(request)


@app.middleware("http")
async def access_log(request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = round((time.perf_counter() - start) * 1000, 1)
    print(
        json.dumps(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": duration,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return response


app.include_router(router, prefix="/api")

WEB_DIR = ROOT_DIR / "web"
WEB_DIR.mkdir(parents=True, exist_ok=True)
settings.output_dir.mkdir(parents=True, exist_ok=True)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/files/{name}")
async def get_output_file(name: str, request: Request):
    safe_name = Path(name).name
    suffix = Path(safe_name).suffix.lower()
    if suffix not in {".html", ".docx", ".pdf"}:
        raise HTTPException(status_code=404, detail="file not found")
    path = (settings.output_dir / safe_name).resolve()
    if settings.output_dir.resolve() not in path.parents:
        raise HTTPException(status_code=404, detail="file not found")
    if settings.auth_token:
        authorized = verify_file_signature(
            safe_name,
            request.query_params.get("exp"),
            request.query_params.get("sig"),
        )
        if not authorized and request.headers.get("x-api-key") == settings.auth_token:
            authorized = True
        if not authorized:
            raise HTTPException(status_code=401, detail="invalid or expired file link")
    if not path.exists():
        raise HTTPException(status_code=404, detail="file not found")
    media = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media)


app.mount("/web", StaticFiles(directory=str(WEB_DIR)), name="web")