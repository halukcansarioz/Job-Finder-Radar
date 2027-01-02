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

class RequestBodyLimitMiddleware:
    """Enforce a real request-body cap, including chunked requests."""
    def __init__(self, app, max_body_bytes: int):
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send):
        if scope.get('type') != 'http' or scope.get('method') != 'POST':
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get('headers', []))
        raw_length = headers.get(b'content-length')
        if raw_length:
            try:
                if int(raw_length) > self.max_body_bytes:
                    await self._reject(send, 413, 'İstek boyutu sınırı aşıldı.')
                    return
            except ValueError:
                await self._reject(send, 400, 'Geçersiz Content-Length başlığı.')
                return

        chunks = []
        total = 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            if message['type'] != 'http.request':
                continue
            chunk = message.get('body', b'')
            total += len(chunk)
            if total > self.max_body_bytes:
                await self._reject(send, 413, 'İstek boyutu sınırı aşıldı.')
                return
            chunks.append(chunk)
            if not message.get('more_body', False):
                break

        body = b''.join(chunks)
        replayed = False

        async def replay_receive():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            return await receive()

        await self.app(scope, replay_receive, send)

    @staticmethod
    async def _reject(send, status_code: int, message: str):
        body = ('{"detail":"' + message + '"}').encode('utf-8')
        await send({
            'type': 'http.response.start',
            'status': status_code,
            'headers': [
                (b'content-type', b'application/json; charset=utf-8'),
                (b'content-length', str(len(body)).encode('ascii')),
                (b'cache-control', b'no-store'),
                (b'x-content-type-options', b'nosniff'),
            ],
        })
        await send({'type': 'http.response.body', 'body': body})


app = FastAPI(title="İş Bulucu AI", version="1.0.0")
app.add_middleware(RequestBodyLimitMiddleware, max_body_bytes=MAX_REQUEST_BYTES)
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


@app.get("/application-backup.js")
def serve_application_backup():
    return FileResponse(ROOT_DIR / "application-backup.js", media_type="application/javascript")


@app.get("/automation-status.js")
def serve_automation_status():
    return FileResponse(ROOT_DIR / "automation-status.js", media_type="application/javascript")


@app.get("/application-history.js")
def serve_application_history():
    return FileResponse(ROOT_DIR / "application-history.js", media_type="application/javascript")


@app.get("/follow-up-tracker.js")
def serve_follow_up_tracker():
    return FileResponse(ROOT_DIR / "follow-up-tracker.js", media_type="application/javascript")

@app.get("/cloud-sync.js")
def serve_cloud_sync():
    return FileResponse(ROOT_DIR / "cloud-sync.js", media_type="application/javascript")


@app.get("/saved-searches.js")
def serve_saved_searches():
    return FileResponse(ROOT_DIR / "saved-searches.js", media_type="application/javascript")


@app.get("/turkey-eligibility.js")
def serve_turkey_eligibility():
    return FileResponse(ROOT_DIR / "turkey-eligibility.js", media_type="application/javascript")


@app.get("/visa-support.js")
def serve_visa_support():
    return FileResponse(ROOT_DIR / "visa-support.js", media_type="application/javascript")


@app.get("/application-next-step.js")
def serve_application_next_step():
    return FileResponse(ROOT_DIR / "application-next-step.js", media_type="application/javascript")


@app.get("/job-filters.js")
def serve_job_filters():
    return FileResponse(ROOT_DIR / "job-filters.js", media_type="application/javascript")


@app.get("/theme.css")
def serve_theme():
    return FileResponse(ROOT_DIR / "theme.css", media_type="text/css")


@app.get("/company-directory.js")
def serve_company_directory():
    return FileResponse(ROOT_DIR / "company-directory.js", media_type="application/javascript")


@app.get("/data/companies.json")
def serve_companies():
    return FileResponse(DATA_DIR / "companies.json", media_type="application/json")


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
