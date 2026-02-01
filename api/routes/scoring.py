"""ATS scoring endpoints."""

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.schemas.score import ScoreRequest, ScoreResponse, ATSScoreResponse, CategoryBreakdown
from db.database import get_db
from db.models import Job, Resume, ATSScore
from scoring.engine import score_resume
from scoring.resume_parser import extract_text_from_pdf

router = APIRouter(prefix="/scoring", tags=["scoring"])


def _get_provider_or_none():
    """Try to get the configured LLM provider, return None if unavailable."""
    try:
        from providers.factory import get_provider
        return get_provider()
    except Exception:
        return None


@router.post("/score", response_model=ScoreResponse)
def score_resume_endpoint(
    request: ScoreRequest,
    db: Session = Depends(get_db),
) -> dict:
    """Score a resume against a job description.

    Accepts either job_id + resume_id (fetches from DB) or raw text.
    """
    # Resolve JD text
    jd_text = request.jd_text
    job = None
    if request.job_id:
        job = db.query(Job).filter(Job.id == request.job_id).first()
        if not job:
            raise HTTPException(status_code=404, detail=f"Job with id {request.job_id} not found")
        if not job.jd_text:
            raise HTTPException(status_code=400, detail="Job has no JD text stored")
        jd_text = job.jd_text

    if not jd_text:
        raise HTTPException(status_code=400, detail="Must provide job_id (with JD text) or jd_text")

    # Resolve resume text
    resume_text = request.resume_text
    resume_path = None
    if request.resume_id:
        resume = db.query(Resume).filter(Resume.id == request.resume_id).first()
        if not resume:
            raise HTTPException(status_code=404, detail=f"Resume with id {request.resume_id} not found")
        resume_path = resume.file_path
        parse_result = extract_text_from_pdf(resume_path)
        if not parse_result.success or not parse_result.text:
            raise HTTPException(status_code=400, detail=f"Failed to extract resume text: {parse_result.error}")
        resume_text = parse_result.text

    if not resume_text:
        raise HTTPException(status_code=400, detail="Must provide resume_id or resume_text")

    # Get LLM provider if requested
    provider = None
    if request.use_llm:
        provider = _get_provider_or_none()

    # Run scoring (async engine, run in sync context)
    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(score_resume(resume_text, jd_text, provider))
    finally:
        loop.close()

    if not result.success:
        raise HTTPException(status_code=500, detail=f"Scoring failed: {result.error}")

    # Store score in DB if we have a job_id
    if request.job_id:
        ats_score = ATSScore(
            job_id=request.job_id,
            resume_path=resume_path or "raw_text",
            overall_score=result.overall_score,
            keyword_score=result.keyword_score,
            format_score=result.format_score,
            experience_score=result.experience_score,
            education_score=result.education_score,
            skills_matched=json.dumps(result.skills_matched),
            skills_missing=json.dumps(result.skills_missing),
            suggestions=json.dumps(result.suggestions),
            llm_analysis=result.llm_analysis,
        )
        db.add(ats_score)
        db.commit()

    return {
        "overall_score": result.overall_score,
        "keyword_score": result.keyword_score,
        "format_score": result.format_score,
        "experience_score": result.experience_score,
        "education_score": result.education_score,
        "skills_matched": result.skills_matched,
        "skills_missing": result.skills_missing,
        "suggestions": result.suggestions,
        "llm_analysis": result.llm_analysis,
        "category_breakdown": CategoryBreakdown(**result.category_breakdown),
    }


@router.get("/{score_id}", response_model=ATSScoreResponse)
def get_score(score_id: int, db: Session = Depends(get_db)) -> ATSScore:
    """Get a stored ATS score by ID."""
    score = db.query(ATSScore).filter(ATSScore.id == score_id).first()
    if not score:
        raise HTTPException(status_code=404, detail=f"Score with id {score_id} not found")
    return score


@router.get("/job/{job_id}", response_model=list[ATSScoreResponse])
def get_scores_for_job(job_id: int, db: Session = Depends(get_db)) -> list[ATSScore]:
    """Get all ATS scores for a specific job."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job with id {job_id} not found")
    return (
        db.query(ATSScore)
        .filter(ATSScore.job_id == job_id)
        .order_by(ATSScore.scored_at.desc())
        .all()
    )
