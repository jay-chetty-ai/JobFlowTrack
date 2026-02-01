"""Pydantic schemas for resume management."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ResumeResponse(BaseModel):
    """Schema for resume response."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    file_path: str
    is_master: bool
    created_at: datetime


class ResumeListResponse(BaseModel):
    """Schema for listing resumes."""
    resumes: list[ResumeResponse]
    total: int
