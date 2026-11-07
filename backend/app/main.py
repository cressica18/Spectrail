"""
backend/app/main.py
===================
SpecTrail FastAPI backend entry point.
"""

from __future__ import annotations
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import signal
import sys

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

def _read_secret_file(secret_name: str) -> str | None:
    """Read a secret from Docker secrets directory (/run/secrets/)."""
    secret_path = Path("/run/secrets") / secret_name
    if secret_path.exists():
        try:
            return secret_path.read_text(encoding="utf-8").strip()
        except Exception:
            pass
    return None

def _get_env_or_secret(env_var: str, secret_name: str) -> str:
    """Get value from environment variable, falling back to Docker secret file."""
    value = os.environ.get(env_var, "").strip()
    if value:
        return value
    secret_value = _read_secret_file(secret_name)
    if secret_value:
        return secret_value
    return ""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.app.api.routes import api_router
from backend.app.pipeline import stop_cleanup_task

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler for startup/shutdown."""
    # Startup: validate configuration
    _validate_startup_config()
    # Setup signal handlers for graceful shutdown
    _setup_signal_handlers()
    yield
    # Shutdown: stop cleanup thread
    stop_cleanup_task()


def _validate_startup_config() -> None:
    """Validate required configuration at startup. Fail fast if critical settings missing."""
    errors: list[str] = []
    warnings: list[str] = []

    # Explicit production mode (fixes F9: setting SPECTRAIL_UPLOAD_CODE no longer silently enables strict production exit)
    # Check both env vars and Docker secrets
    upload_code = _get_env_or_secret("SPECTRAIL_UPLOAD_CODE", "upload_code")
    admin_secret = _get_env_or_secret("SPECTRAIL_ADMIN_SECRET", "admin_secret")
    cors_origins = _get_env_or_secret("SPECTRAIL_CORS_ORIGINS", "")
    is_production = os.environ.get("SPECTRAIL_PRODUCTION", "").lower() in ("1", "true", "yes")

    # Check critical secrets
    gemini_key = _get_env_or_secret("GEMINI_API_KEY", "gemini_api_key")
    if not gemini_key:
        msg = "GEMINI_API_KEY not set — LLM extraction calls will fail"
        if is_production:
            errors.append(msg)
        else:
            warnings.append(msg)
    elif gemini_key == "your-gemini-api-key-here":
        errors.append("GEMINI_API_KEY appears to be the placeholder value")

    groq_key = _get_env_or_secret("GROQ_API_KEY", "groq_api_key")
    if not groq_key:
        msg = "GROQ_API_KEY not set — LLM investigation calls will fail"
        if is_production:
            errors.append(msg)
        else:
            warnings.append(msg)
    elif groq_key == "your-groq-api-key-here":
        errors.append("GROQ_API_KEY appears to be the placeholder value")

    # Check execution mode
    exec_mode = os.environ.get("SPECTRAIL_EXEC_MODE", "").lower().strip()
    if exec_mode not in ("docker", "trusted_only", "disabled", ""):
        warnings.append(f"Unknown SPECTRAIL_EXEC_MODE='{exec_mode}' — will auto-detect")

    # Check upload code for public deployments
    if not upload_code:
        msg = "SPECTRAIL_UPLOAD_CODE not set — upload endpoints are OPEN (development only)"
        if is_production:
            errors.append(msg)
        else:
            warnings.append(msg)

    # Check admin secret
    if not admin_secret:
        msg = "SPECTRAIL_ADMIN_SECRET not set — admin endpoints are OPEN (development only)"
        if is_production:
            errors.append(msg)
        else:
            warnings.append(msg)

    # Check ownership HMAC secret
    hmac_secret = _get_env_or_secret("SPECTRAIL_OWNERSHIP_HMAC_SECRET", "ownership_hmac_secret")
    if not hmac_secret and upload_code:
        msg = "SPECTRAIL_OWNERSHIP_HMAC_SECRET not set — rotating upload code breaks existing job access"
        if is_production:
            errors.append(msg)
        else:
            warnings.append(msg)

    # Check daily token cap
    daily_cap = os.environ.get("SPECTRAIL_DAILY_TOKENS_CAP", "").strip()
    if daily_cap:
        try:
            cap_val = int(daily_cap)
            if cap_val <= 0:
                errors.append("SPECTRAIL_DAILY_TOKENS_CAP must be a positive integer")
        except ValueError:
            errors.append(f"SPECTRAIL_DAILY_TOKENS_CAP must be an integer, got '{daily_cap}'")

    # Check CORS origins
    if not cors_origins:
        warnings.append("SPECTRAIL_CORS_ORIGINS not set — defaulting to localhost-only for development")
    elif cors_origins == "*" and is_production:
        errors.append("SPECTRAIL_CORS_ORIGINS='*' is not allowed in production")

    # Log results
    if warnings:
        logger.warning("Startup configuration warnings:")
        for w in warnings:
            logger.warning("  - %s", w)
    if errors:
        logger.error("Startup configuration errors:")
        for e in errors:
            logger.error("  - %s", e)
        if is_production:
            logger.error("Production mode detected with critical configuration errors — exiting")
            sys.exit(1)
        # In development, log and continue


def _setup_signal_handlers() -> None:
    """Set up signal handlers for graceful shutdown."""
    prev_sigterm = signal.getsignal(signal.SIGTERM)
    prev_sigint = signal.getsignal(signal.SIGINT)

    def _shutdown(signum: int, frame) -> None:
        logger.info("Received signal %d, initiating graceful shutdown...", signum)
        stop_cleanup_task()
        if callable(prev_sigterm) and signum == signal.SIGTERM:
            prev_sigterm(signum, frame)
        elif callable(prev_sigint) and signum == signal.SIGINT:
            prev_sigint(signum, frame)
        else:
            sys.exit(0)

    try:
        signal.signal(signal.SIGTERM, _shutdown)
        signal.signal(signal.SIGINT, _shutdown)
    except (ValueError, OSError):
        # Not in main thread or signals not supported
        pass


def _parse_cors_origins() -> list[str]:
    """Parse CORS origins from environment variable.
    
    SPECTRAIL_CORS_ORIGINS should be a comma-separated list of origins.
    Examples:
        "http://localhost:5173,https://app.example.com"
        "*"  (allow all - NOT RECOMMENDED FOR PRODUCTION)
    """
    raw = os.environ.get("SPECTRAIL_CORS_ORIGINS", "").strip()
    if not raw:
        # Development default: allow Vite dev server and local file access
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    if raw == "*":
        logger.warning("CORS configured to allow ALL origins (*) — NOT RECOMMENDED FOR PRODUCTION")
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(
    title="SpecTrail API",
    description="Evidence-seeking requirements verification engine",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS configuration — restrictive by default
_cors_origins = _parse_cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)

# Security headers middleware
class SecurityHeadersMiddleware:
    """Add security headers to all responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: dict) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                # Security headers
                headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"x-xss-protection", b"1; mode=block"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"geolocation=(), microphone=(), camera=()"),
                ])
                # HSTS — only add in production (behind HTTPS reverse proxy).
                # Enabled automatically via SPECTRAIL_PRODUCTION=1; omitted in
                # dev to avoid locking localhost over non-HTTPS.
                if os.environ.get("SPECTRAIL_PRODUCTION", "").lower() in ("1", "true", "yes"):
                    headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


app.add_middleware(SecurityHeadersMiddleware)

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


# Request timeout middleware
class RequestTimeoutMiddleware:
    """Middleware to enforce request timeout."""

    def __init__(self, app: ASGIApp, timeout_seconds: float = 300.0) -> None:
        self.app = app
        self.timeout_seconds = timeout_seconds

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        import asyncio

        async def run_with_timeout():
            await self.app(scope, receive, send)

        try:
            await asyncio.wait_for(run_with_timeout(), timeout=self.timeout_seconds)
        except asyncio.TimeoutError:
            response = JSONResponse(
                status_code=504,
                content={"detail": f"Request timeout after {self.timeout_seconds}s"},
            )
            await response(scope, receive, send)


# Configure timeout from env (default 5 minutes)
_REQUEST_TIMEOUT = float(os.environ.get("SPECTRAIL_REQUEST_TIMEOUT", "300"))
app.add_middleware(RequestTimeoutMiddleware, timeout_seconds=_REQUEST_TIMEOUT)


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
