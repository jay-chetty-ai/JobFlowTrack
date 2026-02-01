"""Email monitoring endpoints (placeholder for Phase 3)."""

from fastapi import APIRouter

router = APIRouter(prefix="/emails", tags=["emails"])


@router.get("/")
def list_emails() -> dict:
    """List monitored emails. Placeholder for Phase 3."""
    return {"message": "Email monitoring coming in Phase 3", "emails": []}
