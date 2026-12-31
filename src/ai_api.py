"""Local-only API for the İş Bulucu AI career assistant."""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated

from .ai_career import AIProviderError, DEFAULT_MODEL, analyse_with_openai

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
load_dotenv(ROOT_DIR / ".env")

API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
MODEL = os.getenv("OPENAI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
AI_PORT = int(os.getenv("AI_PORT", "8765"))
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
ALLOWED_ORIGINS = {f"http://127.0.0.1:{AI_PORT}", f"http://localhost:{AI_PORT}"}
MAX_REQUEST_BYTES = 16_384

app = FastAPI(title="İş Bulucu AI", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(ALLOWED_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

_request_lock = threading.Lock()
_request_times: dict[str, deque[float]] = defaultdict(deque)
_RATE_LIMIT = 5
_RATE_WINDOW_SECONDS = 600


class JobInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=180)
    company: str = Field(default="", max_length=160)
    location: str = Field(default="", max_length=120)
    summary: str = Field(default="", max_length=6000)


class CandidateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skills: list[Annotated[str, Field(max_length=80)]] = Field(default_factory=list, max_length=40)
    education: str = Field(default="", max_length=200)
    experience_summary: str = Field(default="", max_length=1800)


class AnalysisInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job: JobInput
    profile: CandidateInput


def _allow_request(client_ip: str, now: float | None = None) -> bool:
    current = time.monotonic() if now is None else now
    with _request_lock:
        history = _request_times.setdefault(client_ip, deque())
        while history and current - history[0] > _RATE_WINDOW_SECONDS:
            history.popleft()
        if len(history) >= _RATE_LIMIT:
            return False
        history.append(current)
        if len(_request_times) > 128:
            stale = [key for key, values in _request_times.items() if not values or current - values[-1] > _RATE_WINDOW_SECONDS]
            for key in stale:
                _request_times.pop(key, None)
        return True


@app.middleware("http")
async def protect_local_service(request: Request, call_next):
    # Loopback binding is primary; validate Host/Origin as defense in depth.
    if request.url.hostname not in ALLOWED_HOSTS:
        return JSONResponse({"detail": "Yalnızca localhost üzerinden erişilebilir."}, status_code=400)
    origin = request.headers.get("origin")
    if origin and origin not in ALLOWED_ORIGINS:
        return JSONResponse({"detail": "Bu kaynaktan gelen istek kabul edilmiyor."}, status_code=403)
    if request.method == "POST":
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_REQUEST_BYTES:
                    return JSONResponse({"detail": "İstek boyutu sınırı aşıldı."}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "Geçersiz Content-Length başlığı."}, status_code=400)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/")
def serve_app():
    return FileResponse(ROOT_DIR / "index.html", media_type="text/html")


@app.get("/cv-parser.js")
def serve_cv_parser():
    return FileResponse(ROOT_DIR / "cv-parser.js", media_type="application/javascript")


@app.get("/application-assistant.js")
def serve_application_assistant():
    return FileResponse(ROOT_DIR / "application-assistant.js", media_type="application/javascript")

@app.get("/profile-transfer.js")
def serve_profile_transfer():
    return FileResponse(ROOT_DIR / "profile-transfer.js", media_type="application/javascript")


@app.get("/data/jobs.json")
def serve_public_jobs():
    path = DATA_DIR / "jobs.json"
    if not path.is_file():
        return JSONResponse({"stats": {"total": 0}, "jobs": []})
    return FileResponse(path, media_type="application/json")


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "configured": bool(API_KEY),
        "model": MODEL,
        "scope": "local-only",
    }


@app.post("/api/ai/analyze")
def analyze(payload: AnalysisInput, request: Request):
    if not API_KEY:
        raise HTTPException(
            status_code=503,
            detail="AI servisi yapılandırılmamış. Yerel .env dosyasına OPENAI_API_KEY ekleyin.",
        )

    client_ip = request.client.host if request.client else "unknown"
    if not _allow_request(client_ip):
        raise HTTPException(
            status_code=429,
            detail="Bu cihaz için 10 dakikada en fazla 5 AI analizi yapılabilir.",
        )

    try:
        result = analyse_with_openai(
            job=payload.job.model_dump(),
            profile=payload.profile.model_dump(),
            api_key=API_KEY,
            model=MODEL,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return {"ok": True, "model": MODEL, "analysis": result}
