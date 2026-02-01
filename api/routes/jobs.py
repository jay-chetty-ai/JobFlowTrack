"""CRUD endpoints for job applications."""

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api.schemas.job import (
    JobCreate,
    JobUpdate,
    JobResponse,
    JobListResponse,
    JobStatus,
    JobSource,
    StatusHistoryCreate,
    StatusHistoryResponse,
)
from db.database import get_db
from db.models import Job, StatusHistory, ATSScore

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("/", response_model=JobResponse, status_code=201)
def create_job(job_data: JobCreate, db: Session = Depends(get_db)) -> Job:
    """Create a new job application."""
    job = Job(
        company=job_data.company,
        position=job_data.position,
        job_url=job_data.job_url,
        source=job_data.source.value,
        source_detail=job_data.source_detail,
        status=job_data.status.value,
        date_applied=job_data.date_applied,
        salary_min=job_data.salary_min,
        salary_max=job_data.salary_max,
        location=job_data.location,
        work_type=job_data.work_type.value if job_data.work_type else None,
        notes=job_data.notes,
        jd_text=job_data.jd_text,
        jd_file_path=job_data.jd_file_path,
        resume_used=job_data.resume_used,
        cover_letter=job_data.cover_letter,
    )
    db.add(job)
    db.flush()

    # Record initial status in history
    history = StatusHistory(
        job_id=job.id,
        old_status=None,
        new_status=job.status,
    )
    db.add(history)
    db.commit()
    db.refresh(job)
    return job


@router.get("/", response_model=JobListResponse)
def list_jobs(
    status: JobStatus | None = Query(None, description="Filter by status"),
    source: JobSource | None = Query(None, description="Filter by source"),
    company: str | None = Query(None, description="Filter by company (partial match)"),
    work_type: str | None = Query(None, description="Filter by work type"),
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(20, ge=1, le=100, description="Items per page"),
    sort_by: str = Query("date_applied", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    db: Session = Depends(get_db),
) -> dict:
    """List all job applications with optional filters and pagination."""
    query = db.query(Job)

    # Apply filters
    if status:
        query = query.filter(Job.status == status.value)
    if source:
        query = query.filter(Job.source == source.value)
    if company:
        query = query.filter(Job.company.ilike(f"%{company}%"))
    if work_type:
        query = query.filter(Job.work_type == work_type)

    # Total count before pagination
    total = query.count()

    # Sorting
    allowed_sort_fields = {
        "date_applied": Job.date_applied,
        "company": Job.company,
        "position": Job.position,
        "status": Job.status,
        "created_at": Job.created_at,
        "updated_at": Job.updated_at,
    }
    sort_column = allowed_sort_fields.get(sort_by, Job.date_applied)
    if sort_order.lower() == "asc":
        query = query.order_by(sort_column.asc())
    else:
        query = query.order_by(sort_column.desc())

    # Pagination
    offset = (page - 1) * per_page
    jobs = query.offset(offset).limit(per_page).all()

    return {
        "jobs": jobs,
        "total": total,
        "page": page,
        "per_page": per_page,
    }


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: int, db: Session = Depends(get_db)) -> Job:
    """Get a single job application by ID."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {job_id} not found")
    return job


@router.put("/{job_id}", response_model=JobResponse)
def update_job(job_id: int, job_data: JobUpdate, db: Session = Depends(get_db)) -> Job:
    """Update a job application."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {job_id} not found")

    update_data = job_data.model_dump(exclude_unset=True)
    old_status = job.status

    for field, value in update_data.items():
        if field == "source" and value is not None:
            value = value.value
        elif field == "status" and value is not None:
            value = value.value
        elif field == "work_type" and value is not None:
            value = value.value
        setattr(job, field, value)

    job.date_updated = datetime.utcnow()
    job.updated_at = datetime.utcnow()

    # Track status change
    if "status" in update_data and update_data["status"] is not None:
        new_status = update_data["status"].value if hasattr(update_data["status"], "value") else update_data["status"]
        if old_status != new_status:
            history = StatusHistory(
                job_id=job.id,
                old_status=old_status,
                new_status=new_status,
            )
            db.add(history)

    db.commit()
    db.refresh(job)
    return job


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a job application."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {job_id} not found")
    db.delete(job)
    db.commit()


@router.post("/{job_id}/status", response_model=StatusHistoryResponse, status_code=201)
def update_status(
    job_id: int,
    status_data: StatusHistoryCreate,
    db: Session = Depends(get_db),
) -> StatusHistory:
    """Update the status of a job and record in history."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {job_id} not found")

    old_status = job.status
    new_status = status_data.new_status.value

    # Update job status
    job.status = new_status
    job.date_updated = datetime.utcnow()
    job.updated_at = datetime.utcnow()

    # Record in status history
    history = StatusHistory(
        job_id=job.id,
        old_status=old_status,
        new_status=new_status,
        notes=status_data.notes,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


@router.get("/{job_id}/history", response_model=list[StatusHistoryResponse])
def get_status_history(job_id: int, db: Session = Depends(get_db)) -> list[StatusHistory]:
    """Get status history for a job application."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {job_id} not found")
    return (
        db.query(StatusHistory)
        .filter(StatusHistory.job_id == job_id)
        .order_by(StatusHistory.changed_at.desc())
        .all()
    )


@router.get("/export/csv")
def export_jobs_csv(db: Session = Depends(get_db)) -> StreamingResponse:
    """Export all jobs with latest ATS score as CSV.

    Returns a StreamingResponse with CSV content-type headers.
    """
    jobs = db.query(Job).order_by(Job.date_applied.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Header row
    writer.writerow([
        "ID", "Company", "Position", "Status", "Source", "Source Detail",
        "Date Applied", "Location", "Work Type", "Salary Min", "Salary Max",
        "Job URL", "Resume Used", "ATS Score", "Notes",
    ])

    for job in jobs:
        # Get latest ATS score
        latest_score = (
            db.query(ATSScore)
            .filter(ATSScore.job_id == job.id)
            .order_by(ATSScore.scored_at.desc())
            .first()
        )
        ats_score = latest_score.overall_score if latest_score else ""

        writer.writerow([
            job.id,
            job.company,
            job.position,
            job.status,
            job.source,
            job.source_detail or "",
            str(job.date_applied),
            job.location or "",
            job.work_type or "",
            job.salary_min or "",
            job.salary_max or "",
            job.job_url or "",
            job.resume_used or "",
            ats_score,
            job.notes or "",
        ])

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=jobhawk_export.csv",
        },
    )
