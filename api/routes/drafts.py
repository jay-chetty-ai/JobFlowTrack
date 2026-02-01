"""CRUD endpoints for draft response management."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.schemas.draft import (
    DraftCreate,
    DraftUpdate,
    DraftResponse,
    DraftListResponse,
    DraftStatus,
    DraftGenerateRequest,
)
from db.database import get_db
from db.models import Draft, Email, Job
from email_agent.draft_generator import (
    generate_draft,
    DraftContext,
)

router = APIRouter(prefix="/drafts", tags=["drafts"])


@router.post("/", response_model=DraftResponse, status_code=201)
def create_draft(draft_data: DraftCreate, db: Session = Depends(get_db)) -> Draft:
    """Create a new draft manually."""
    # Validate foreign keys
    if draft_data.email_id:
        email = db.query(Email).filter(Email.id == draft_data.email_id).first()
        if not email:
            raise HTTPException(status_code=404, detail=f"Email with id {draft_data.email_id} not found")
    if draft_data.job_id:
        job = db.query(Job).filter(Job.id == draft_data.job_id).first()
        if not job:
            raise HTTPException(status_code=404, detail=f"Job with id {draft_data.job_id} not found")

    draft = Draft(
        email_id=draft_data.email_id,
        job_id=draft_data.job_id,
        draft_text=draft_data.draft_text,
        status=draft_data.status.value,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


@router.get("/", response_model=DraftListResponse)
def list_drafts(
    status: DraftStatus | None = Query(None, description="Filter by status"),
    job_id: int | None = Query(None, description="Filter by job ID"),
    email_id: int | None = Query(None, description="Filter by email ID"),
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> dict:
    """List drafts with optional filters and pagination."""
    query = db.query(Draft)

    if status:
        query = query.filter(Draft.status == status.value)
    if job_id is not None:
        query = query.filter(Draft.job_id == job_id)
    if email_id is not None:
        query = query.filter(Draft.email_id == email_id)

    total = query.count()
    offset = (page - 1) * per_page
    drafts = query.order_by(Draft.created_at.desc()).offset(offset).limit(per_page).all()

    return {
        "drafts": drafts,
        "total": total,
        "page": page,
        "per_page": per_page,
    }


@router.get("/{draft_id}", response_model=DraftResponse)
def get_draft(draft_id: int, db: Session = Depends(get_db)) -> Draft:
    """Get a single draft by ID."""
    draft = db.query(Draft).filter(Draft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft with id {draft_id} not found")
    return draft


@router.put("/{draft_id}", response_model=DraftResponse)
def update_draft(draft_id: int, draft_data: DraftUpdate, db: Session = Depends(get_db)) -> Draft:
    """Update a draft (edit text, approve, discard)."""
    draft = db.query(Draft).filter(Draft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft with id {draft_id} not found")

    update_data = draft_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field == "status" and value is not None:
            value = value.value
        setattr(draft, field, value)

    # Mark reviewed_at when status changes from pending
    if "status" in update_data and update_data["status"] is not None:
        draft.reviewed_at = datetime.utcnow()

    db.commit()
    db.refresh(draft)
    return draft


@router.delete("/{draft_id}", status_code=204)
def delete_draft(draft_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a draft."""
    draft = db.query(Draft).filter(Draft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft with id {draft_id} not found")
    db.delete(draft)
    db.commit()


@router.post("/{draft_id}/approve", response_model=DraftResponse)
def approve_draft(draft_id: int, db: Session = Depends(get_db)) -> Draft:
    """Approve a pending draft."""
    draft = db.query(Draft).filter(Draft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft with id {draft_id} not found")
    if draft.status != "pending":
        raise HTTPException(status_code=400, detail=f"Draft is already {draft.status}")

    draft.status = "approved"
    draft.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/{draft_id}/discard", response_model=DraftResponse)
def discard_draft(draft_id: int, db: Session = Depends(get_db)) -> Draft:
    """Discard a pending draft."""
    draft = db.query(Draft).filter(Draft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft with id {draft_id} not found")
    if draft.status != "pending":
        raise HTTPException(status_code=400, detail=f"Draft is already {draft.status}")

    draft.status = "discarded"
    draft.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/generate", response_model=DraftResponse, status_code=201)
def generate_draft_for_email(
    req: DraftGenerateRequest,
    db: Session = Depends(get_db),
) -> Draft:
    """Generate a draft reply for an email using templates.

    Uses the draft generator with template fallback (no LLM required).
    The draft is stored with status "pending".
    """
    email = db.query(Email).filter(Email.id == req.email_id).first()
    if not email:
        raise HTTPException(status_code=404, detail=f"Email with id {req.email_id} not found")

    # Build context from email and optional job
    job = None
    job_id = req.job_id or email.job_id
    if job_id:
        job = db.query(Job).filter(Job.id == job_id).first()

    context = DraftContext(
        email_from=email.from_address,
        email_subject=email.subject or "",
        email_body=email.body_full or email.body_preview or "",
        email_type=email.email_type or "unknown",
        company=job.company if job else "",
        position=job.position if job else "",
        jd_summary=(job.jd_text or "")[:500] if job else "",
    )

    result = generate_draft(context)

    draft = Draft(
        email_id=email.id,
        job_id=job_id,
        draft_text=result.draft_text,
        status="pending",
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft
