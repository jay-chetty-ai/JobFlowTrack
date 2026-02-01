"""Pydantic schemas for contact management."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, ConfigDict


class ContactRole(str, Enum):
    """Valid contact roles."""
    recruiter = "recruiter"
    hiring_manager = "hiring_manager"
    referral = "referral"
    other = "other"


class ContactCreate(BaseModel):
    """Schema for creating a new contact."""
    name: str = Field(..., min_length=1, max_length=255, description="Contact name")
    email: str | None = Field(None, max_length=255, description="Email address")
    phone: str | None = Field(None, max_length=50, description="Phone number")
    company: str | None = Field(None, max_length=255, description="Company name")
    role: ContactRole | None = Field(None, description="Contact role")
    linkedin: str | None = Field(None, max_length=500, description="LinkedIn URL")
    notes: str | None = Field(None, description="Notes about this contact")


class ContactUpdate(BaseModel):
    """Schema for updating a contact. All fields optional."""
    name: str | None = Field(None, min_length=1, max_length=255)
    email: str | None = Field(None, max_length=255)
    phone: str | None = Field(None, max_length=50)
    company: str | None = Field(None, max_length=255)
    role: ContactRole | None = None
    linkedin: str | None = Field(None, max_length=500)
    notes: str | None = None


class ContactResponse(BaseModel):
    """Full contact response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    role: str | None = None
    linkedin: str | None = None
    notes: str | None = None
    created_at: datetime


class ContactListResponse(BaseModel):
    """Paginated contact list response."""
    contacts: list[ContactResponse]
    total: int
    page: int
    per_page: int


class ContactLinkRequest(BaseModel):
    """Request to link a contact to a job."""
    contact_id: int = Field(..., description="Contact ID to link")
    job_id: int = Field(..., description="Job ID to link to")
