"""Pydantic schemas for ATS scoring."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ScoreRequest(BaseModel):
    """Request to score a resume against a job."""
    job_id: int | None = Field(None, description="Job ID (uses JD from the job)")
    resume_id: int | None = Field(None, description="Resume ID (uses stored resume)")
    resume_text: str | None = Field(None, description="Raw resume text (alternative to resume_id)")
    jd_text: str | None = Field(None, description="Raw JD text (alternative to job_id)")
    use_llm: bool = Field(True, description="Whether to use LLM for deep analysis")


class CategoryBreakdown(BaseModel):
    """Score breakdown by category."""
    keyword_match: float = 0.0
    skills_match: float = 0.0
    experience_relevance: float = 0.0
    format_readability: float = 0.0
    action_verbs_metrics: float = 0.0
    education_match: float = 0.0


class ScoreResponse(BaseModel):
    """Full scoring response."""
    overall_score: float
    keyword_score: float
    format_score: float
    experience_score: float
    education_score: float
    skills_matched: list[str]
    skills_missing: list[str]
    suggestions: list[str]
    llm_analysis: str
    category_breakdown: CategoryBreakdown


class ATSScoreResponse(BaseModel):
    """Schema for stored ATS score from database."""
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
