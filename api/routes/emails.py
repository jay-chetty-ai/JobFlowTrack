"""Email monitoring endpoints — full CRUD for monitored emails."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.schemas.email import (
    EmailResponse,
    EmailListResponse,
    EmailListItem,
    EmailStatsResponse,
    EmailTypeStat,
    EmailMarkReadResponse,
)
from db.database import get_db
from db.models import Email

router = APIRouter(prefix="/emails", tags=["emails"])


@router.get("/", response_model=EmailListResponse)
def list_emails(
    email_type: str | None = Query(None, description="Filter by email type"),
    job_id: int | None = Query(None, description="Filter by linked job ID"),
    is_read: bool | None = Query(None, description="Filter by read status"),
    date_from: datetime | None = Query(None, description="Filter from date"),
    date_to: datetime | None = Query(None, description="Filter to date"),
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(20, ge=1, le=100, description="Items per page"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    db: Session = Depends(get_db),
) -> dict:
    """List monitored emails with filters and pagination."""
    query = db.query(Email)

    # Apply filters
    if email_type:
        query = query.filter(Email.email_type == email_type)
    if job_id is not None:
        query = query.filter(Email.job_id == job_id)
    if is_read is not None:
        query = query.filter(Email.is_read == is_read)
    if date_from:
        query = query.filter(Email.received_at >= date_from)
    if date_to:
        query = query.filter(Email.received_at <= date_to)

    # Total count
    total = query.count()

    # Sorting
    if sort_order.lower() == "asc":
        query = query.order_by(Email.received_at.asc())
    else:
        query = query.order_by(Email.received_at.desc())

    # Pagination
    offset = (page - 1) * per_page
    emails = query.offset(offset).limit(per_page).all()

    return {
        "emails": emails,
        "total": total,
        "page": page,
        "per_page": per_page,
    }


@router.get("/stats", response_model=EmailStatsResponse)
def get_email_stats(db: Session = Depends(get_db)) -> dict:
    """Get email statistics — total, unread, count by type."""
    total = db.query(Email).count()
    unread = db.query(Email).filter(Email.is_read == False).count()

    # Count by type
    type_counts = (
        db.query(Email.email_type, func.count(Email.id))
        .group_by(Email.email_type)
        .all()
    )

    by_type = [
        EmailTypeStat(email_type=t or "unknown", count=c)
        for t, c in type_counts
    ]

    return {
        "total": total,
        "unread": unread,
        "by_type": by_type,
    }


@router.get("/{email_id}", response_model=EmailResponse)
def get_email(email_id: int, db: Session = Depends(get_db)) -> Email:
    """Get a single email with full body."""
    email = db.query(Email).filter(Email.id == email_id).first()
    if not email:
        raise HTTPException(status_code=404, detail=f"Email with id {email_id} not found")
    return email


@router.put("/{email_id}/read", response_model=EmailMarkReadResponse)
def mark_email_read(email_id: int, db: Session = Depends(get_db)) -> dict:
    """Mark an email as read."""
    email = db.query(Email).filter(Email.id == email_id).first()
    if not email:
        raise HTTPException(status_code=404, detail=f"Email with id {email_id} not found")

    email.is_read = True
    db.commit()
    db.refresh(email)

    return {"id": email.id, "is_read": email.is_read}
