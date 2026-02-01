"""Analytics endpoints (placeholder for Phase 4)."""

from fastapi import APIRouter

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/")
def get_analytics() -> dict:
    """Get dashboard analytics. Placeholder for Phase 4."""
    return {"message": "Analytics coming in Phase 4"}
