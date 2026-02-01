"""Pydantic schemas for ATS scoring (placeholder for Phase 2)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ATSScoreResponse(BaseModel):
    """Schema for ATS score response."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    resume_path: str
    overall_score: float
    keyword_score: float | None
    format_score: float | None
    experience_score: float | None
    education_score: float | None
    skills_matched: str | None
    skills_missing: str | None
    suggestions: str | None
    llm_analysis: str | None
    scored_at: datetime
