"""
backend/app/main.py
===================
SpecTrail FastAPI backend entry point.
"""

from __future__ import annotations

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

app.include_router(api_router)


@app.get("/")
def root():
    return {
        "service": "SpecTrail",
        "status": "online",
        "docs": "/docs",
        "api": "/api",
    }
