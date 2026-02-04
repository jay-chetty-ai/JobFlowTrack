"""Health check and readiness endpoints.

/health  — basic liveness (always 200 if the process is running)
/ready   — readiness: checks DB, optionally Gmail and LLM provider
"""

import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from db.database import get_db

logger = logging.getLogger("jobflowtrack.api.health")

router = APIRouter(tags=["health"])

# Set at app startup
_start_time = time.time()

VERSION = "1.0.0"


@router.get("/health")
def health_check() -> dict:
    """Liveness probe — returns 200 if the process is alive.

    Lightweight — no DB or external checks.
    """
    return {
        "status": "healthy",
        "version": VERSION,
        "uptime_seconds": round(time.time() - _start_time, 1),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready")
def readiness_check(db: Session = Depends(get_db)) -> dict:
    """Readiness probe — checks that dependencies are available.

    Checks:
    - Database connection (required)
    - Gmail API (optional, best-effort)
    - LLM provider (optional, best-effort)
    """
    checks: dict[str, dict] = {}
    all_ok = True

    # 1. Database check (required)
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {"status": "ok"}
    except Exception as e:
        checks["database"] = {"status": "error", "detail": str(e)}
        all_ok = False
        logger.error(f"Readiness check: database failed: {e}")

    # 2. Gmail API check (optional)
    try:
        from config.settings import get_settings
        settings = get_settings()
        if settings.gmail_client_id and settings.email_address:
            checks["gmail"] = {"status": "configured", "email": settings.email_address}
        else:
            checks["gmail"] = {"status": "not_configured"}
    except Exception as e:
        checks["gmail"] = {"status": "error", "detail": str(e)}

    # 3. LLM provider check (optional)
    try:
        from config.settings import get_settings
        settings = get_settings()
        provider_name = settings.llm_provider
        model = settings.llm_model

        # Check if the API key is set for the configured provider
        key_map = {
            "gemini": settings.gemini_api_key,
            "claude": settings.anthropic_api_key,
            "openai": settings.openai_api_key,
            "ollama": "local",  # No key needed
        }
        api_key = key_map.get(provider_name, "")
        if api_key:
            checks["llm"] = {
                "status": "configured",
                "provider": provider_name,
                "model": model,
            }
        else:
            checks["llm"] = {
                "status": "not_configured",
                "provider": provider_name,
                "detail": "API key not set",
            }
    except Exception as e:
        checks["llm"] = {"status": "error", "detail": str(e)}

    status_code = "ready" if all_ok else "not_ready"

    return {
        "status": status_code,
        "version": VERSION,
        "uptime_seconds": round(time.time() - _start_time, 1),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }
