"""
backend/app/main.py
===================
SpecTrail FastAPI backend entry point.
"""

from __future__ import annotations

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes import api_router

app = FastAPI(
    title="SpecTrail API",
    description="Evidence-seeking requirements verification engine",
    version="0.2.0",
)

# Enable permissive CORS for local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app.include_router(api_router)

_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

if _FRONTEND_DIST.is_dir():
    _assets_dir = _FRONTEND_DIST / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/", include_in_schema=False)
    async def serve_index():
        index_file = _FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        return {"service": "SpecTrail", "status": "online"}

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_static_or_spa(full_path: str):
        target = _FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        index_file = _FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        return {"service": "SpecTrail", "status": "online"}
else:
    @app.get("/")
    def root():
        return {
            "service": "SpecTrail",
            "status": "online",
            "docs": "/docs",
            "api": "/api",
        }
