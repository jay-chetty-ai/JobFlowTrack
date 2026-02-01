"""ATS scoring endpoints (placeholder for Phase 2)."""

from fastapi import APIRouter

router = APIRouter(prefix="/scoring", tags=["scoring"])


@router.get("/")
def get_scoring_info() -> dict:
    """ATS scoring info. Placeholder for Phase 2."""
    return {"message": "ATS scoring coming in Phase 2"}
