"""Pydantic schemas for email monitoring (placeholder for Phase 3)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EmailResponse(BaseModel):
    """Schema for email response."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int | None
    message_id: str
    thread_id: str | None
    from_address: str
    from_name: str | None
    subject: str | None
    body_preview: str | None
    received_at: datetime
    email_type: str | None
    is_read: bool
    notified: bool
    created_at: datetime
