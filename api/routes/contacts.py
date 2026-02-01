"""CRUD endpoints for contact management."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.schemas.contact import (
    ContactCreate,
    ContactUpdate,
    ContactResponse,
    ContactListResponse,
    ContactLinkRequest,
)
from db.database import get_db
from db.models import Contact, Job, job_contacts_table

router = APIRouter(prefix="/contacts", tags=["contacts"])


@router.post("/", response_model=ContactResponse, status_code=201)
def create_contact(contact_data: ContactCreate, db: Session = Depends(get_db)) -> Contact:
    """Create a new contact."""
    contact = Contact(
        name=contact_data.name,
        email=contact_data.email,
        phone=contact_data.phone,
        company=contact_data.company,
        role=contact_data.role.value if contact_data.role else None,
        linkedin=contact_data.linkedin,
        notes=contact_data.notes,
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


@router.get("/", response_model=ContactListResponse)
def list_contacts(
    company: str | None = Query(None, description="Filter by company (partial match)"),
    role: str | None = Query(None, description="Filter by role"),
    search: str | None = Query(None, description="Search by name or email"),
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> dict:
    """List contacts with optional filters and pagination."""
    query = db.query(Contact)

    if company:
        query = query.filter(Contact.company.ilike(f"%{company}%"))
    if role:
        query = query.filter(Contact.role == role)
    if search:
        query = query.filter(
            (Contact.name.ilike(f"%{search}%")) | (Contact.email.ilike(f"%{search}%"))
        )

    total = query.count()
    offset = (page - 1) * per_page
    contacts = query.order_by(Contact.name.asc()).offset(offset).limit(per_page).all()

    return {
        "contacts": contacts,
        "total": total,
        "page": page,
        "per_page": per_page,
    }


# ── Link/unlink routes MUST come before /{contact_id} to avoid path conflict ──

@router.post("/link", status_code=201)
def link_contact_to_job(req: ContactLinkRequest, db: Session = Depends(get_db)) -> dict:
    """Link a contact to a job via the job_contacts table."""
    contact = db.query(Contact).filter(Contact.id == req.contact_id).first()
    if not contact:
        raise HTTPException(status_code=404, detail=f"Contact with id {req.contact_id} not found")

    job = db.query(Job).filter(Job.id == req.job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {req.job_id} not found")

    # Check if already linked
    if contact in job.contacts:
        raise HTTPException(status_code=409, detail="Contact is already linked to this job")

    job.contacts.append(contact)
    db.commit()

    return {"message": f"Contact {req.contact_id} linked to job {req.job_id}"}


@router.delete("/link", status_code=204)
def unlink_contact_from_job(
    contact_id: int = Query(..., description="Contact ID to unlink"),
    job_id: int = Query(..., description="Job ID to unlink from"),
    db: Session = Depends(get_db),
) -> None:
    """Unlink a contact from a job."""
    contact = db.query(Contact).filter(Contact.id == contact_id).first()
    if not contact:
        raise HTTPException(status_code=404, detail=f"Contact with id {contact_id} not found")

    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {job_id} not found")

    if contact not in job.contacts:
        raise HTTPException(status_code=404, detail="Contact is not linked to this job")

    job.contacts.remove(contact)
    db.commit()


# ── Single-contact CRUD routes (path param routes) ──

@router.get("/{contact_id}", response_model=ContactResponse)
def get_contact(contact_id: int, db: Session = Depends(get_db)) -> Contact:
    """Get a single contact by ID."""
    contact = db.query(Contact).filter(Contact.id == contact_id).first()
    if not contact:
        raise HTTPException(status_code=404, detail=f"Contact with id {contact_id} not found")
    return contact


@router.put("/{contact_id}", response_model=ContactResponse)
def update_contact(contact_id: int, contact_data: ContactUpdate, db: Session = Depends(get_db)) -> Contact:
    """Update a contact."""
    contact = db.query(Contact).filter(Contact.id == contact_id).first()
    if not contact:
        raise HTTPException(status_code=404, detail=f"Contact with id {contact_id} not found")

    update_data = contact_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field == "role" and value is not None:
            value = value.value
        setattr(contact, field, value)

    db.commit()
    db.refresh(contact)
    return contact


@router.delete("/{contact_id}", status_code=204)
def delete_contact(contact_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a contact."""
    contact = db.query(Contact).filter(Contact.id == contact_id).first()
    if not contact:
        raise HTTPException(status_code=404, detail=f"Contact with id {contact_id} not found")
    db.delete(contact)
    db.commit()
