"""Pydantic schemas for job application CRUD operations."""

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator, ConfigDict


class JobStatus(str, Enum):
    """Valid job application statuses."""
    applied = "applied"
    screening = "screening"
    phone_screen = "phone_screen"
    interview = "interview"
    technical = "technical"
    final = "final"
    offer = "offer"
    rejected = "rejected"
    withdrawn = "withdrawn"
    ghosted = "ghosted"


class JobSource(str, Enum):
    """Valid job application sources."""
    company_website = "company_website"
    linkedin = "linkedin"
    recruiter = "recruiter"
    referral = "referral"
    indeed = "indeed"
    other = "other"


class WorkType(str, Enum):
    """Valid work type options."""
    remote = "remote"
    hybrid = "hybrid"
    onsite = "onsite"


# --- Status History ---

class StatusHistoryCreate(BaseModel):
    """Schema for creating a status history entry."""
    new_status: JobStatus
    notes: str | None = None


class StatusHistoryResponse(BaseModel):
    """Schema for status history response."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    old_status: str | None
    new_status: str
    changed_at: datetime
    notes: str | None


# --- Job Schemas ---

class JobCreate(BaseModel):
    """Schema for creating a new job application."""
    company: str = Field(..., min_length=1, max_length=255, description="Company name")
    position: str = Field(..., min_length=1, max_length=255, description="Job position title")
    job_url: str | None = Field(None, max_length=2048, description="Link to original posting")
    source: JobSource = Field(..., description="Where you found this job")
    source_detail: str | None = Field(None, max_length=500, description="Recruiter name, referral contact, etc.")
    status: JobStatus = Field(default=JobStatus.applied, description="Application status")
    date_applied: date = Field(..., description="Date application was submitted")
    salary_min: int | None = Field(None, ge=0, description="Minimum salary")
    salary_max: int | None = Field(None, ge=0, description="Maximum salary")
    location: str | None = Field(None, max_length=255, description="City/Remote/Hybrid")
    work_type: WorkType | None = Field(None, description="remote, hybrid, or onsite")
    notes: str | None = Field(None, description="Application notes")
    jd_text: str | None = Field(None, description="Full job description text")
    jd_file_path: str | None = Field(None, description="Path to stored JD file")
    resume_used: str | None = Field(None, max_length=255, description="Which resume version was sent")
    cover_letter: str | None = Field(None, description="Cover letter text if used")

    @field_validator("salary_max")
    @classmethod
    def salary_max_gte_min(cls, v: int | None, info) -> int | None:
        """Ensure salary_max >= salary_min if both are set."""
        salary_min = info.data.get("salary_min")
        if v is not None and salary_min is not None and v < salary_min:
            raise ValueError("salary_max must be greater than or equal to salary_min")
        return v


class JobUpdate(BaseModel):
    """Schema for updating a job application. All fields optional."""
    company: str | None = Field(None, min_length=1, max_length=255)
    position: str | None = Field(None, min_length=1, max_length=255)
    job_url: str | None = Field(None, max_length=2048)
    source: JobSource | None = None
    source_detail: str | None = Field(None, max_length=500)
    status: JobStatus | None = None
    date_applied: date | None = None
    salary_min: int | None = Field(None, ge=0)
    salary_max: int | None = Field(None, ge=0)
    location: str | None = Field(None, max_length=255)
    work_type: WorkType | None = None
    notes: str | None = None
    jd_text: str | None = None
    jd_file_path: str | None = None
    resume_used: str | None = Field(None, max_length=255)
    cover_letter: str | None = None

    @field_validator("salary_max")
    @classmethod
    def salary_max_gte_min(cls, v: int | None, info) -> int | None:
        salary_min = info.data.get("salary_min")
        if v is not None and salary_min is not None and v < salary_min:
            raise ValueError("salary_max must be greater than or equal to salary_min")
        return v


class JobResponse(BaseModel):
    """Schema for a single job application response."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    position: str
    job_url: str | None
    source: str
    source_detail: str | None
    status: str
    date_applied: date
    date_updated: datetime | None
    salary_min: int | None
    salary_max: int | None
    location: str | None
    work_type: str | None
    notes: str | None
    jd_text: str | None
    jd_file_path: str | None
    resume_used: str | None
    cover_letter: str | None
    created_at: datetime
    updated_at: datetime
    status_history: list[StatusHistoryResponse] = []


class JobListResponse(BaseModel):
    """Schema for paginated job list response."""
    jobs: list[JobResponse]
    total: int
    page: int
    per_page: int


# --- URL Extraction Schemas ---

class URLExtractRequest(BaseModel):
    """Request to extract job data from a URL."""
    url: str = Field(..., min_length=10, max_length=4096, description="Job posting URL")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v.strip()


class ExtractedJobData(BaseModel):
    """Structured job data extracted from a URL."""
    company: str | None = None
    position: str | None = None
    job_url: str | None = None
    source: str | None = None
    source_detail: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    location: str | None = None
    work_type: str | None = None
    jd_text: str | None = None


class URLExtractResponse(BaseModel):
    """Response from URL extraction endpoint."""
    success: bool
    data: ExtractedJobData | None = None
    error: str | None = None
    warnings: list[str] = []
