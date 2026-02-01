"""Resume management endpoints (placeholder for Phase 2)."""

from fastapi import APIRouter

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.get("/")
def list_resumes() -> dict:
    """List all resumes. Placeholder for Phase 2."""
    return {"message": "Resume management coming in Phase 2", "resumes": []}
