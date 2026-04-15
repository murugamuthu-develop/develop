"""FastAPI entry point for the FESEM Calibration backend."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import audit, auth, crm, instruments, sessions
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Bucket creation is best-effort - failures should not crash the API.
    try:
        from app.services.storage import ensure_bucket
        ensure_bucket()
    except Exception as exc:  # pragma: no cover
        print(f"[startup] Warning: object store init failed: {exc}")
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "ISO 16700:2016 + ISO/IEC 17025:2017 compliant calibration system "
        "for Field Emission Scanning Electron Microscopes. All measurement "
        "uncertainty calculations follow JCGM 100:2008 (GUM)."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(instruments.router)
app.include_router(crm.router)
app.include_router(sessions.router)
app.include_router(audit.router)


@app.get("/healthz", tags=["meta"])
def healthz():
    return {"status": "ok", "service": settings.app_name, "version": app.version}
