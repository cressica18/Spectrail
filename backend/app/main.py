"""
backend/app/main.py
===================
SpecTrail FastAPI backend entry point.
"""

from __future__ import annotations
from contextlib import asynccontextmanager

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.app.api.routes import api_router
from backend.app.pipeline import stop_cleanup_task


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler for startup/shutdown."""
    # Startup: cleanup thread is started lazily on first job
    yield
    # Shutdown: stop cleanup thread
    stop_cleanup_task()


app = FastAPI(
    title="SpecTrail API",
    description="Evidence-seeking requirements verification engine",
    version="0.2.0",
    lifespan=lifespan,
)

# Enable permissive CORS for local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request body size limit (matches Caddy 8MB + some overhead)
_MAX_BODY_SIZE = 10 * 1024 * 1024  # 10 MB


class BodySizeLimitMiddleware:
    """Middleware to enforce request body size limit, including chunked encoding."""

    def __init__(self, app: ASGIApp, max_size: int) -> None:
        self.app = app
        self.max_size = max_size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Check Content-Length header first (fast path)
        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > self.max_size:
                    response = JSONResponse(
                        status_code=413,
                        content={"detail": f"Request body exceeds maximum size of {self.max_size} bytes"},
                    )
                    await response(scope, receive, send)
                    return
            except ValueError:
                pass  # Invalid header, fall through to streaming check

        # For chunked encoding or missing Content-Length, wrap receive to count bytes
        bytes_received = 0
        limit_exceeded = False

        async def limited_receive() -> dict:
            nonlocal bytes_received, limit_exceeded
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                bytes_received += len(body)
                if bytes_received > self.max_size:
                    limit_exceeded = True
                    # Return a response directly instead of raising
                    response = JSONResponse(
                        status_code=413,
                        content={"detail": f"Request body exceeds maximum size of {self.max_size} bytes"},
                    )
                    await response(scope, receive, send)
                    # Signal to stop processing by returning a special message
                    # but we've already sent the response
                    raise StopAsyncIteration("Body size limit exceeded")
            elif message["type"] == "http.disconnect":
                # Client disconnected - stop counting
                pass
            return message

        try:
            await self.app(scope, limited_receive, send)
        except StopAsyncIteration:
            # Limit was exceeded, response already sent
            pass
        except Exception:
            # Any other exception - re-raise
            if not limit_exceeded:
                raise


app.add_middleware(BodySizeLimitMiddleware, max_size=_MAX_BODY_SIZE)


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
