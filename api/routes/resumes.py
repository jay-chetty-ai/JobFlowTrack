"""Resume management endpoints."""

import os
import shutil
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlalchemy.orm import Session

from api.schemas.resume import ResumeResponse, ResumeListResponse
from config.settings import get_settings
from db.database import get_db
from db.models import Resume

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _get_resume_dir() -> str:
    """Get the resume storage directory, creating it if needed."""
    settings = get_settings()
    resume_dir = settings.resume_dir
    os.makedirs(resume_dir, exist_ok=True)
    return resume_dir


@router.post("/", response_model=ResumeResponse, status_code=201)
def upload_resume(
    file: UploadFile = File(...),
    name: str = Form(None),
    is_master: bool = Form(False),
    db: Session = Depends(get_db),
) -> Resume:
    """Upload a resume PDF file.

    Stores the file in the resumes directory and creates a DB record.
    """
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    # Read file content
    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    # Generate unique filename
    resume_name = name or os.path.splitext(file.filename)[0]
    unique_id = uuid.uuid4().hex[:8]
    filename = f"{unique_id}_{file.filename}"

    resume_dir = _get_resume_dir()
    file_path = os.path.join(resume_dir, filename)

    # Write file
    with open(file_path, "wb") as f:
        f.write(content)

    # Create DB record
    resume = Resume(
        name=resume_name,
        file_path=file_path,
        is_master=is_master,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return resume


@router.get("/", response_model=ResumeListResponse)
def list_resumes(db: Session = Depends(get_db)) -> dict:
    """List all uploaded resumes."""
    resumes = db.query(Resume).order_by(Resume.created_at.desc()).all()
    return {"resumes": resumes, "total": len(resumes)}


@router.get("/{resume_id}", response_model=ResumeResponse)
def get_resume(resume_id: int, db: Session = Depends(get_db)) -> Resume:
    """Get a specific resume by ID."""
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=404, detail=f"Resume with id {resume_id} not found")
    return resume


@router.delete("/{resume_id}", status_code=204)
def delete_resume(resume_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a resume and its file."""
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=404, detail=f"Resume with id {resume_id} not found")

    # Remove file if it exists
    if os.path.exists(resume.file_path):
        os.remove(resume.file_path)

    db.delete(resume)
    db.commit()
