"""FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from db.models import Base
from db.database import get_engine
from api.routes import jobs, resumes, scoring, emails, analytics, drafts, contacts
from api.routes.health import router as health_router
from api.error_handlers import register_error_handlers
from config.logging import setup_logging, RequestLoggingMiddleware
from config.settings import get_settings

logger = logging.getLogger("jobflowtrack.api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create database tables on startup, configure logging."""
    settings = get_settings()

    # Set up structured logging
    setup_logging(
        level=settings.log_level,
        log_file=settings.log_file or None,
        json_format=settings.log_json,
    )

    logger.info("JobFlowTrack API starting up", extra={"version": "1.0.0"})

    Base.metadata.create_all(bind=get_engine())
    logger.info("Database tables initialized")

    yield

    logger.info("JobFlowTrack API shutting down")


app = FastAPI(
    title="JobFlowTrack API",
    description="Intelligent Job Application Tracker — ATS scoring, email monitoring, analytics",
    version="1.0.0",
    lifespan=lifespan,
)

# ── Middleware (order matters: first added = outermost) ─────────────────

# Request logging
app.add_middleware(RequestLoggingMiddleware)

# Rate limiting
try:
    from api.rate_limiter import RateLimitMiddleware

    settings = get_settings()
    app.add_middleware(
        RateLimitMiddleware,
        default_limit=settings.rate_limit_default,
        path_limits={
            "/api/v1/scoring": settings.rate_limit_scoring,
        },
    )
except Exception:
    # Don't crash if rate limiter fails to init — log and continue
    pass

# ── Error handlers ─────────────────────────────────────────────────────

register_error_handlers(app)

# ── Routes ─────────────────────────────────────────────────────────────

# Health check routes (no prefix)
app.include_router(health_router)

# API routes
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(resumes.router, prefix="/api/v1")
app.include_router(scoring.router, prefix="/api/v1")
app.include_router(emails.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(drafts.router, prefix="/api/v1")
app.include_router(contacts.router, prefix="/api/v1")


@app.get("/")
def root() -> dict:
    """Root endpoint."""
    return {
        "app": "JobFlowTrack",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "ready": "/ready",
    }
