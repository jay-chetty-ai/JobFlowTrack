"""SQLAlchemy ORM models matching PLAN.md §4 schema."""

from datetime import datetime, date
from typing import Optional

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    Float,
    Date,
    DateTime,
    ForeignKey,
    Table,
)
from sqlalchemy.orm import DeclarativeBase, relationship, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


# Association table for many-to-many: jobs <-> contacts
job_contacts_table = Table(
    "job_contacts",
    Base.metadata,
    Column("job_id", Integer, ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
    Column("contact_id", Integer, ForeignKey("contacts.id", ondelete="CASCADE"), primary_key=True),
)

# Alias for backward compat
JobContact = job_contacts_table


class Job(Base):
    """Core job application tracking."""

    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company = Column(String, nullable=False)
    position = Column(String, nullable=False)
    job_url = Column(String, nullable=True)
    source = Column(String, nullable=False)
    source_detail = Column(String, nullable=True)
    status = Column(String, default="applied")
    date_applied = Column(Date, nullable=False)
    date_updated = Column(DateTime, nullable=True)
    salary_min = Column(Integer, nullable=True)
    salary_max = Column(Integer, nullable=True)
    location = Column(String, nullable=True)
    work_type = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    jd_text = Column(Text, nullable=True)
    jd_file_path = Column(String, nullable=True)
    resume_used = Column(String, nullable=True)
    cover_letter = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships (no type annotations to avoid SQLAlchemy 2.0 Mapped[] issues)
    status_history = relationship(
        "StatusHistory", back_populates="job", cascade="all, delete-orphan"
    )
    ats_scores = relationship(
        "ATSScore", back_populates="job", cascade="all, delete-orphan"
    )
    emails = relationship(
        "Email", back_populates="job", cascade="all, delete-orphan"
    )
    drafts = relationship(
        "Draft", back_populates="job", cascade="all, delete-orphan"
    )
    contacts = relationship(
        "Contact", secondary=job_contacts_table, back_populates="jobs"
    )


class StatusHistory(Base):
    """Tracks status changes with timestamps."""

    __tablename__ = "status_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    old_status = Column(String, nullable=True)
    new_status = Column(String, nullable=False)
    changed_at = Column(DateTime, default=datetime.utcnow)
    notes = Column(Text, nullable=True)

    job = relationship("Job", back_populates="status_history")


class ATSScore(Base):
    """ATS scoring results (placeholder — full scoring in Phase 2)."""

    __tablename__ = "ats_scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    resume_path = Column(String, nullable=False)
    overall_score = Column(Float, nullable=False)
    keyword_score = Column(Float, nullable=True)
    format_score = Column(Float, nullable=True)
    experience_score = Column(Float, nullable=True)
    education_score = Column(Float, nullable=True)
    skills_matched = Column(Text, nullable=True)  # JSON array
    skills_missing = Column(Text, nullable=True)  # JSON array
    suggestions = Column(Text, nullable=True)  # JSON array
    llm_analysis = Column(Text, nullable=True)
    scored_at = Column(DateTime, default=datetime.utcnow)

    job = relationship("Job", back_populates="ats_scores")


class Resume(Base):
    """Resume versions storage."""

    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    is_master = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Email(Base):
    """Monitored emails (placeholder — full email in Phase 3)."""

    __tablename__ = "emails"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=True)
    message_id = Column(String, unique=True, nullable=False)
    thread_id = Column(String, nullable=True)
    from_address = Column(String, nullable=False)
    from_name = Column(String, nullable=True)
    subject = Column(String, nullable=True)
    body_preview = Column(Text, nullable=True)
    body_full = Column(Text, nullable=True)
    received_at = Column(DateTime, nullable=False)
    email_type = Column(String, nullable=True)
    is_read = Column(Boolean, default=False)
    notified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    job = relationship("Job", back_populates="emails")
    drafts = relationship("Draft", back_populates="email", cascade="all, delete-orphan")


class Draft(Base):
    """Draft responses (placeholder — full drafts in Phase 4)."""

    __tablename__ = "drafts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email_id = Column(Integer, ForeignKey("emails.id"), nullable=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=True)
    draft_text = Column(Text, nullable=False)
    status = Column(String, default="pending")
    created_at = Column(DateTime, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)

    email = relationship("Email", back_populates="drafts")
    job = relationship("Job", back_populates="drafts")


class Contact(Base):
    """Contacts (recruiters, hiring managers)."""

    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    company = Column(String, nullable=True)
    role = Column(String, nullable=True)
    linkedin = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    jobs = relationship("Job", secondary=job_contacts_table, back_populates="contacts")
