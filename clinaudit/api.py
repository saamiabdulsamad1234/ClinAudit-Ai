"""HTTP API (FastAPI)."""

from __future__ import annotations

import hmac
import json
import logging
import sys
import time
import uuid
from importlib import resources
from threading import Lock

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from . import __version__
from .config import Settings, get_settings
from .pipeline import Auditor, InputTooLarge, make_verifier
from .schemas import AuditRequest, AuditResponse

log = logging.getLogger("clinaudit")

REQUESTS = Counter("clinaudit_requests_total", "Audit requests", ["backend", "status"])
CLAIMS = Counter("clinaudit_claims_total", "Audited claims by label", ["backend", "label"])
LATENCY = Histogram("clinaudit_audit_seconds", "Audit latency", ["backend"],
                    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30))


class _JsonFormatter(logging.Formatter):
    _skip = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message"}

    def format(self, record: logging.LogRecord) -> str:
        data = {"ts": round(record.created, 3), "level": record.levelname, "msg": record.getMessage()}
        data.update({k: v for k, v in record.__dict__.items() if k not in self._skip})
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str)


def _configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    _configure_logging(settings.log_level)

    app = FastAPI(
        title="ClinAudit",
        version=__version__,
        description="Flags contradicted and unsupported statements in AI-generated clinical notes. "
                    "Research prototype; not for clinical use.",
    )
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type", "X-API-Key"])

    auditors: dict[str, Auditor] = {}
    lock = Lock()

    def get_auditor(backend: str) -> Auditor:
        if backend not in settings.allowed_backends:
            raise HTTPException(400, f"Backend '{backend}' is not enabled on this server.")
        with lock:
            if backend not in auditors:
                try:
                    auditors[backend] = Auditor(settings, make_verifier(backend, settings))
                except (RuntimeError, ValueError) as e:
                    raise HTTPException(503, f"Backend '{backend}' unavailable: {e}") from e
            return auditors[backend]

    api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
    valid_keys = [k.get_secret_value().encode() for k in settings.api_keys if k.get_secret_value()]

    def require_key(key: str | None = Depends(api_key_header)) -> None:
        if not valid_keys:
            return
        if not key or not any(hmac.compare_digest(key.encode(), k) for k in valid_keys):
            raise HTTPException(401, "Missing or invalid X-API-Key.")

    max_body = (settings.max_source_chars + settings.max_note_chars) * 4 + 10_000

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > max_body:
            return JSONResponse({"detail": "Request body too large."}, status_code=413, headers={"X-Request-ID": rid})
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        log.info("request", extra={"request_id": rid, "method": request.method, "path": request.url.path,
                                   "status": response.status_code, "ms": round((time.perf_counter() - t0) * 1000, 1)})
        return response

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/ready", tags=["ops"])
    def ready() -> dict:
        get_auditor(settings.backend)
        return {"status": "ready", "default_backend": settings.backend}

    @app.get("/metrics", tags=["ops"], include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def ui() -> str:
        return resources.files("clinaudit").joinpath("static/index.html").read_text(encoding="utf-8")

    @app.post("/v1/audit", response_model=AuditResponse, tags=["audit"], dependencies=[Depends(require_key)])
    def audit(req: AuditRequest) -> AuditResponse:
        backend = req.backend or settings.backend
        auditor = get_auditor(backend)
        t0 = time.perf_counter()
        try:
            result = auditor.audit(req.source, note=req.note, claims=req.claims)
        except InputTooLarge as e:
            REQUESTS.labels(backend, "too_large").inc()
            raise HTTPException(413, str(e)) from e
        except Exception:
            REQUESTS.labels(backend, "error").inc()
            log.exception("audit_failed", extra={"backend": backend})
            raise HTTPException(500, "Audit failed.") from None
        LATENCY.labels(backend).observe(time.perf_counter() - t0)
        REQUESTS.labels(backend, "ok").inc()
        for c in result.claims:
            CLAIMS.labels(backend, c.label.value).inc()
        extra = {"backend": backend, "claims": result.summary.claims, "flagged": result.summary.claims - result.summary.supported}
        if settings.log_text:
            extra["note"] = req.note
        log.info("audit", extra=extra)
        return result

    return app
