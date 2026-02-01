"""Pydantic schemas for email monitoring API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EmailResponse(BaseModel):
    """Full email response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int | None = None
    message_id: str
    thread_id: str | None = None
    from_address: str
    from_name: str | None = None
    subject: str | None = None
    body_preview: str | None = None
    body_full: str | None = None
    received_at: datetime
    email_type: str | None = None
    is_read: bool = False
    notified: bool = False
    created_at: datetime


class EmailListItem(BaseModel):
    """Email list item (without full body for lighter responses)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int | None = None
    message_id: str
    thread_id: str | None = None
    from_address: str
    from_name: str | None = None
    subject: str | None = None
    body_preview: str | None = None
    received_at: datetime
    email_type: str | None = None
    is_read: bool = False
    notified: bool = False
    created_at: datetime


class EmailListResponse(BaseModel):
    """Paginated email list response."""

    emails: list[EmailListItem]
    total: int
    page: int
    per_page: int


class EmailTypeStat(BaseModel):
    """Count for a single email type."""

    email_type: str
    count: int


class EmailStatsResponse(BaseModel):
    """Email statistics response."""

    total: int
    unread: int
    by_type: list[EmailTypeStat]


class EmailMarkReadResponse(BaseModel):
    """Response for marking email as read."""

    id: int
    is_read: bool
