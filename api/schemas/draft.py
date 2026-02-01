"""Pydantic schemas for draft response management."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, ConfigDict


class DraftStatus(str, Enum):
    """Valid draft statuses."""
    pending = "pending"
    approved = "approved"
    discarded = "discarded"


class DraftCreate(BaseModel):
    """Schema for creating a draft manually."""
    email_id: int | None = Field(None, description="Associated email ID")
    job_id: int | None = Field(None, description="Associated job ID")
    draft_text: str = Field(..., min_length=1, description="Draft response text")
    status: DraftStatus = Field(default=DraftStatus.pending, description="Draft status")


class DraftUpdate(BaseModel):
    """Schema for updating a draft (edit text, change status)."""
    draft_text: str | None = Field(None, min_length=1, description="Updated draft text")
    status: DraftStatus | None = Field(None, description="Updated status")


class DraftResponse(BaseModel):
    """Full draft response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    email_id: int | None = None
    job_id: int | None = None
    draft_text: str
    status: str
    created_at: datetime
    reviewed_at: datetime | None = None


class DraftListResponse(BaseModel):
    """Paginated draft list response."""
    drafts: list[DraftResponse]
    total: int
    page: int
    per_page: int


class DraftGenerateRequest(BaseModel):
    """Request to generate a draft for an email."""
    email_id: int = Field(..., description="Email to generate a draft for")
    job_id: int | None = Field(None, description="Associated job for context")
