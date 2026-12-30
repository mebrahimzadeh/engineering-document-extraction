"""FastAPI app: engineering document extraction with HITL review.
Synthetic demo data only. Author: Mohammad Ebrahimzadeh.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import init_db
from .routers import documents, exports, reports, review

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Engineering Document Extraction (Synthetic Demo)", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(documents.router)
app.include_router(review.router)
app.include_router(exports.router)
app.include_router(reports.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "synthetic": True, "provider": settings.extraction_provider}


# Lightweight RTL review UI (static) served by the backend for one-command local runs;
# docker-compose also serves it as its own frontend service. See README "Scope reductions".
_frontend = Path(__file__).resolve().parents[2] / "frontend"
if _frontend.exists():
    app.mount("/ui", StaticFiles(directory=str(_frontend), html=True), name="ui")


@app.get("/")
def root():
    return {"service": "engineering-document-extraction", "synthetic": True,
            "ui": "/ui/", "docs": "/docs", "health": "/api/health"}
