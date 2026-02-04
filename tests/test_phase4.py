"""Comprehensive tests for Phase 4: Intelligence Layer.

Covers:
- Draft generator (template + mocked LLM, different email types)
- Draft CRUD API (create, list, update, approve, discard, delete, generate)
- Analytics calculations (summary, per-week, funnel, source, response rate, follow-up)
- Follow-up reminder logic
- CSV export format and content
- Contact CRUD API (create, list, update, delete, link/unlink)
"""

import csv
import io
import os
import sys
from datetime import datetime, date, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.models import Job, Email, Draft, Contact, ATSScore, StatusHistory
from email_agent.draft_generator import (
    generate_draft,
    generate_draft_from_template,
    generate_draft_with_llm,
    DraftContext,
    DraftType,
    GeneratedDraft,
    _extract_recruiter_name,
    _determine_draft_type,
)
from tests.conftest import VALID_JOB_DATA, MINIMAL_JOB_DATA


# ============================================================================
# Helper factories
# ============================================================================

def _create_job(db: Session, **overrides) -> Job:
    """Create a test job in the database."""
    defaults = {
        "company": "TestCo",
        "position": "Engineer",
        "source": "linkedin",
        "status": "applied",
        "date_applied": date(2026, 1, 15),
    }
    defaults.update(overrides)
    job = Job(**defaults)
    db.add(job)
    db.flush()

    # Add initial status history
    history = StatusHistory(job_id=job.id, old_status=None, new_status=job.status)
    db.add(history)
    db.commit()
    db.refresh(job)
    return job


def _create_email(db: Session, job: Job | None = None, **overrides) -> Email:
    """Create a test email in the database."""
    defaults = {
        "message_id": f"msg_{datetime.utcnow().timestamp()}",
        "from_address": "recruiter@testco.com",
        "from_name": "Jane Recruiter",
        "subject": "Re: Your application",
        "body_preview": "Thank you for your application...",
        "body_full": "Thank you for your application. We'd like to discuss the next steps.",
        "received_at": datetime.utcnow(),
        "email_type": "recruiter_reply",
    }
    defaults.update(overrides)
    if job:
        defaults["job_id"] = job.id
    email = Email(**defaults)
    db.add(email)
    db.commit()
    db.refresh(email)
    return email


def _create_draft(db: Session, email: Email | None = None, job: Job | None = None, **overrides) -> Draft:
    """Create a test draft in the database."""
    defaults = {
        "draft_text": "Thank you for reaching out. I'm interested in this role.",
        "status": "pending",
    }
    defaults.update(overrides)
    if email:
        defaults["email_id"] = email.id
    if job:
        defaults["job_id"] = job.id
    draft = Draft(**defaults)
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


def _create_contact(db: Session, **overrides) -> Contact:
    """Create a test contact in the database."""
    defaults = {
        "name": "Jane Recruiter",
        "email": "jane@testco.com",
        "company": "TestCo",
        "role": "recruiter",
    }
    defaults.update(overrides)
    contact = Contact(**defaults)
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


# ============================================================================
# 1. Draft Generator Tests
# ============================================================================

class TestDraftGeneratorTemplates:
    """Test template-based draft generation (no LLM)."""

    def test_recruiter_reply_template(self) -> None:
        ctx = DraftContext(
            email_from="jane@acme.com",
            email_subject="Re: Security Architect position",
            email_body="We'd like to learn more about your background.",
            email_type="recruiter_reply",
            company="Acme Corp",
            position="Security Architect",
        )
        result = generate_draft_from_template(ctx)
        assert result.success
        assert result.draft_type == DraftType.RECRUITER_REPLY
        assert "Acme Corp" in result.draft_text
        assert "Security Architect" in result.draft_text
        assert "Jay" in result.draft_text

    def test_interview_scheduling_template(self) -> None:
        ctx = DraftContext(
            email_from="hr@techco.com",
            email_subject="Interview invitation",
            email_body="We'd like to schedule an interview.",
            email_type="interview_invite",
            company="TechCo",
            position="Software Engineer",
        )
        result = generate_draft_from_template(ctx)
        assert result.success
        assert result.draft_type == DraftType.INTERVIEW_SCHEDULING
        assert "TechCo" in result.draft_text
        assert "availability" in result.draft_text.lower()

    def test_follow_up_template(self) -> None:
        ctx = DraftContext(
            email_from="recruiter@bigcorp.com",
            email_subject="Following up",
            email_body="Just following up on your application.",
            email_type="follow_up",
            company="BigCorp",
            position="DevOps Lead",
        )
        result = generate_draft_from_template(ctx)
        assert result.success
        assert result.draft_type == DraftType.FOLLOW_UP
        assert "BigCorp" in result.draft_text

    def test_general_template_for_unknown_type(self) -> None:
        ctx = DraftContext(
            email_from="someone@company.com",
            email_subject="Hello",
            email_body="Some message.",
            email_type="unknown",
            company="SomeCo",
            position="Some Role",
        )
        result = generate_draft_from_template(ctx)
        assert result.success
        assert result.draft_type == DraftType.GENERAL

    def test_template_without_company(self) -> None:
        ctx = DraftContext(
            email_from="recruiter@company.com",
            email_subject="Opportunity",
            email_body="We have an opportunity.",
            email_type="recruiter_reply",
        )
        result = generate_draft_from_template(ctx)
        assert result.success
        assert " at " not in result.draft_text.split("position")[0]

    def test_custom_candidate_name(self) -> None:
        ctx = DraftContext(
            email_from="recruiter@company.com",
            email_subject="Opportunity",
            email_body="Interested in you.",
            email_type="recruiter_reply",
            candidate_name="John",
        )
        result = generate_draft_from_template(ctx)
        assert "John" in result.draft_text


class TestDraftGeneratorHelpers:
    """Test helper functions."""

    def test_extract_recruiter_name_from_full_name(self) -> None:
        assert _extract_recruiter_name("jane@acme.com", "Jane Smith") == "Jane"

    def test_extract_recruiter_name_from_email(self) -> None:
        assert _extract_recruiter_name("john.doe@acme.com") == "John Doe"

    def test_determine_draft_type_mapping(self) -> None:
        assert _determine_draft_type("recruiter_reply") == DraftType.RECRUITER_REPLY
        assert _determine_draft_type("interview_invite") == DraftType.INTERVIEW_SCHEDULING
        assert _determine_draft_type("follow_up") == DraftType.FOLLOW_UP
        assert _determine_draft_type("unknown") == DraftType.GENERAL
        assert _determine_draft_type("rejection") == DraftType.GENERAL


class TestDraftGeneratorWithLLM:
    """Test LLM-powered draft generation with mocked provider."""

    def test_llm_draft_generation(self) -> None:
        mock_provider = MagicMock()
        mock_provider.analyze = AsyncMock(
            return_value="Dear Jane,\n\nThank you for considering me for the Security Architect role at Acme Corp.\n\nBest,\nJay"
        )

        ctx = DraftContext(
            email_from="jane@acme.com",
            email_subject="Re: Application",
            email_body="We'd like to discuss your background.",
            email_type="recruiter_reply",
            company="Acme Corp",
            position="Security Architect",
        )
        result = generate_draft(ctx, provider=mock_provider)
        assert result.success
        assert "Acme Corp" in result.draft_text
        mock_provider.analyze.assert_called_once()

    def test_llm_failure_falls_back_to_template(self) -> None:
        mock_provider = MagicMock()
        mock_provider.analyze = AsyncMock(side_effect=Exception("LLM unavailable"))

        ctx = DraftContext(
            email_from="jane@acme.com",
            email_subject="Re: Application",
            email_body="Interested in your profile.",
            email_type="recruiter_reply",
            company="Acme Corp",
            position="Security Architect",
        )
        result = generate_draft(ctx, provider=mock_provider)
        assert result.success  # Falls back to template
        assert "Acme Corp" in result.draft_text

    def test_generate_draft_without_provider_uses_template(self) -> None:
        ctx = DraftContext(
            email_from="jane@acme.com",
            email_subject="Re: Application",
            email_body="Let's discuss.",
            email_type="recruiter_reply",
            company="Acme Corp",
            position="Security Architect",
        )
        result = generate_draft(ctx, provider=None)
        assert result.success
        assert result.draft_type == DraftType.RECRUITER_REPLY


# ============================================================================
# 2. Draft CRUD API Tests
# ============================================================================

class TestDraftCRUDAPI:
    """Test draft CRUD endpoints."""

    def test_create_draft(self, client: TestClient, db_session: Session) -> None:
        resp = client.post("/api/v1/drafts/", json={
            "draft_text": "Thank you for reaching out.",
            "status": "pending",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["draft_text"] == "Thank you for reaching out."
        assert data["status"] == "pending"
        assert data["id"] is not None

    def test_create_draft_with_job(self, client: TestClient, db_session: Session) -> None:
        # Create a job first
        job = _create_job(db_session)
        resp = client.post("/api/v1/drafts/", json={
            "draft_text": "Excited about this role.",
            "job_id": job.id,
        })
        assert resp.status_code == 201
        assert resp.json()["job_id"] == job.id

    def test_create_draft_with_invalid_job(self, client: TestClient) -> None:
        resp = client.post("/api/v1/drafts/", json={
            "draft_text": "Test",
            "job_id": 9999,
        })
        assert resp.status_code == 404

    def test_create_draft_with_invalid_email(self, client: TestClient) -> None:
        resp = client.post("/api/v1/drafts/", json={
            "draft_text": "Test",
            "email_id": 9999,
        })
        assert resp.status_code == 404

    def test_list_drafts(self, client: TestClient, db_session: Session) -> None:
        _create_draft(db_session)
        _create_draft(db_session, draft_text="Second draft", status="approved")

        resp = client.get("/api/v1/drafts/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["drafts"]) == 2

    def test_list_drafts_filter_by_status(self, client: TestClient, db_session: Session) -> None:
        _create_draft(db_session, status="pending")
        _create_draft(db_session, draft_text="Approved draft", status="approved")

        resp = client.get("/api/v1/drafts/", params={"status": "pending"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["drafts"][0]["status"] == "pending"

    def test_get_draft(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session)
        resp = client.get(f"/api/v1/drafts/{draft.id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == draft.id

    def test_get_draft_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/drafts/9999")
        assert resp.status_code == 404

    def test_update_draft_text(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session)
        resp = client.put(f"/api/v1/drafts/{draft.id}", json={
            "draft_text": "Updated draft text.",
        })
        assert resp.status_code == 200
        assert resp.json()["draft_text"] == "Updated draft text."

    def test_update_draft_status(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session)
        resp = client.put(f"/api/v1/drafts/{draft.id}", json={
            "status": "approved",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "approved"
        assert data["reviewed_at"] is not None

    def test_approve_draft(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session)
        resp = client.post(f"/api/v1/drafts/{draft.id}/approve")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "approved"
        assert data["reviewed_at"] is not None

    def test_approve_already_approved_draft(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session, status="approved")
        resp = client.post(f"/api/v1/drafts/{draft.id}/approve")
        assert resp.status_code == 400

    def test_discard_draft(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session)
        resp = client.post(f"/api/v1/drafts/{draft.id}/discard")
        assert resp.status_code == 200
        assert resp.json()["status"] == "discarded"

    def test_discard_already_discarded_draft(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session, status="discarded")
        resp = client.post(f"/api/v1/drafts/{draft.id}/discard")
        assert resp.status_code == 400

    def test_delete_draft(self, client: TestClient, db_session: Session) -> None:
        draft = _create_draft(db_session)
        resp = client.delete(f"/api/v1/drafts/{draft.id}")
        assert resp.status_code == 204

        # Verify gone
        resp = client.get(f"/api/v1/drafts/{draft.id}")
        assert resp.status_code == 404

    def test_delete_draft_not_found(self, client: TestClient) -> None:
        resp = client.delete("/api/v1/drafts/9999")
        assert resp.status_code == 404

    def test_generate_draft_for_email(self, client: TestClient, db_session: Session) -> None:
        job = _create_job(db_session, company="Acme Corp", position="Security Architect")
        email = _create_email(db_session, job=job, email_type="recruiter_reply")

        resp = client.post("/api/v1/drafts/generate", json={
            "email_id": email.id,
            "job_id": job.id,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "pending"
        assert data["email_id"] == email.id
        assert data["job_id"] == job.id
        assert len(data["draft_text"]) > 10

    def test_generate_draft_for_nonexistent_email(self, client: TestClient) -> None:
        resp = client.post("/api/v1/drafts/generate", json={"email_id": 9999})
        assert resp.status_code == 404


# ============================================================================
# 3. Analytics Tests
# ============================================================================

class TestAnalyticsSummary:
    """Test analytics summary endpoint."""

    def test_empty_summary(self, client: TestClient) -> None:
        resp = client.get("/api/v1/analytics/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_applications"] == 0
        assert data["response_rate"] == 0.0
        assert data["offers"] == 0

    def test_summary_with_data(self, client: TestClient, db_session: Session) -> None:
        _create_job(db_session, status="applied")
        _create_job(db_session, company="B", status="screening")
        _create_job(db_session, company="C", status="offer")
        _create_job(db_session, company="D", status="rejected")

        resp = client.get("/api/v1/analytics/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_applications"] == 4
        assert data["response_rate"] == 75.0  # 3 of 4 moved past applied
        assert data["offers"] == 1
        assert data["active_applications"] == 3  # not rejected


class TestAnalyticsApplicationsPerWeek:
    """Test applications per week endpoint."""

    def test_empty_data(self, client: TestClient) -> None:
        resp = client.get("/api/v1/analytics/applications-per-week")
        assert resp.status_code == 200
        data = resp.json()
        assert data["weeks"] == []
        assert data["counts"] == []

    def test_with_recent_jobs(self, client: TestClient, db_session: Session) -> None:
        today = date.today()
        _create_job(db_session, date_applied=today)
        _create_job(db_session, company="B", date_applied=today)
        _create_job(db_session, company="C", date_applied=today - timedelta(days=7))

        resp = client.get("/api/v1/analytics/applications-per-week", params={"weeks": 4})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["weeks"]) >= 1
        assert sum(data["counts"]) == 3


class TestAnalyticsStatusFunnel:
    """Test status funnel endpoint."""

    def test_empty_funnel(self, client: TestClient) -> None:
        resp = client.get("/api/v1/analytics/status-funnel")
        assert resp.status_code == 200
        data = resp.json()
        assert "funnel" in data

    def test_funnel_with_data(self, client: TestClient, db_session: Session) -> None:
        _create_job(db_session, status="applied")
        _create_job(db_session, company="B", status="interview")

        resp = client.get("/api/v1/analytics/status-funnel")
        assert resp.status_code == 200
        data = resp.json()
        assert data["funnel"]["applied"] >= 1


class TestAnalyticsSourceEffectiveness:
    """Test source effectiveness endpoint."""

    def test_empty_sources(self, client: TestClient) -> None:
        resp = client.get("/api/v1/analytics/source-effectiveness")
        assert resp.status_code == 200
        data = resp.json()
        assert data["sources"] == []

    def test_source_response_rates(self, client: TestClient, db_session: Session) -> None:
        _create_job(db_session, source="linkedin", status="applied")
        _create_job(db_session, company="B", source="linkedin", status="interview")
        _create_job(db_session, company="C", source="referral", status="offer")

        resp = client.get("/api/v1/analytics/source-effectiveness")
        assert resp.status_code == 200
        data = resp.json()

        sources = {s["source"]: s for s in data["sources"]}
        assert "linkedin" in sources
        assert sources["linkedin"]["total"] == 2
        assert sources["linkedin"]["response_rate"] == 50.0
        assert "referral" in sources
        assert sources["referral"]["response_rate"] == 100.0


class TestAnalyticsResponseRateOverTime:
    """Test response rate over time endpoint."""

    def test_empty_data(self, client: TestClient) -> None:
        resp = client.get("/api/v1/analytics/response-rate-over-time")
        assert resp.status_code == 200
        data = resp.json()
        assert data["weeks"] == []
        assert data["rates"] == []

    def test_with_data(self, client: TestClient, db_session: Session) -> None:
        today = date.today()
        _create_job(db_session, date_applied=today, status="applied")
        _create_job(db_session, company="B", date_applied=today, status="interview")

        resp = client.get("/api/v1/analytics/response-rate-over-time", params={"weeks": 4})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["weeks"]) >= 1
        assert data["rates"][0] == 50.0


# ============================================================================
# 4. Follow-up Reminder Tests
# ============================================================================

class TestFollowUpReminders:
    """Test follow-up reminder logic."""

    def test_no_stale_jobs(self, client: TestClient, db_session: Session) -> None:
        # Job applied today — not stale
        _create_job(db_session, date_applied=date.today())

        resp = client.get("/api/v1/analytics/follow-up-needed", params={"stale_days": 7})
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 0

    def test_stale_job_flagged(self, client: TestClient, db_session: Session) -> None:
        # Job applied 10 days ago, no emails
        old_date = date.today() - timedelta(days=10)
        _create_job(db_session, date_applied=old_date)

        resp = client.get("/api/v1/analytics/follow-up-needed", params={"stale_days": 7})
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1
        assert data["jobs"][0]["days_since_applied"] >= 10

    def test_stale_job_with_recent_email_not_flagged(self, client: TestClient, db_session: Session) -> None:
        old_date = date.today() - timedelta(days=10)
        job = _create_job(db_session, date_applied=old_date)

        # But has recent email
        _create_email(db_session, job=job, received_at=datetime.utcnow())

        resp = client.get("/api/v1/analytics/follow-up-needed", params={"stale_days": 7})
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 0

    def test_rejected_job_not_flagged(self, client: TestClient, db_session: Session) -> None:
        old_date = date.today() - timedelta(days=10)
        _create_job(db_session, date_applied=old_date, status="rejected")

        resp = client.get("/api/v1/analytics/follow-up-needed", params={"stale_days": 7})
        assert resp.status_code == 200
        assert resp.json()["count"] == 0

    def test_custom_stale_days(self, client: TestClient, db_session: Session) -> None:
        old_date = date.today() - timedelta(days=5)
        _create_job(db_session, date_applied=old_date)

        # 7 days — not stale yet
        resp = client.get("/api/v1/analytics/follow-up-needed", params={"stale_days": 7})
        assert resp.json()["count"] == 0

        # 3 days — stale
        resp = client.get("/api/v1/analytics/follow-up-needed", params={"stale_days": 3})
        assert resp.json()["count"] == 1


# ============================================================================
# 5. CSV Export Tests
# ============================================================================

class TestCSVExport:
    """Test CSV export endpoint."""

    def test_export_empty(self, client: TestClient) -> None:
        resp = client.get("/api/v1/jobs/export/csv")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "text/csv; charset=utf-8"
        assert "jobflowtrack_export.csv" in resp.headers["content-disposition"]

        # Parse CSV
        reader = csv.reader(io.StringIO(resp.text))
        rows = list(reader)
        assert len(rows) == 1  # Header only
        assert rows[0][0] == "ID"
        assert "ATS Score" in rows[0]

    def test_export_with_jobs(self, client: TestClient, db_session: Session) -> None:
        job = _create_job(db_session, company="ExportCo", position="Export Role")

        resp = client.get("/api/v1/jobs/export/csv")
        assert resp.status_code == 200

        reader = csv.reader(io.StringIO(resp.text))
        rows = list(reader)
        assert len(rows) == 2  # Header + 1 job
        assert rows[1][1] == "ExportCo"
        assert rows[1][2] == "Export Role"

    def test_export_with_ats_score(self, client: TestClient, db_session: Session) -> None:
        job = _create_job(db_session, company="ScoredCo")

        # Add an ATS score
        score = ATSScore(
            job_id=job.id,
            resume_path="/path/to/resume.pdf",
            overall_score=85.5,
        )
        db_session.add(score)
        db_session.commit()

        resp = client.get("/api/v1/jobs/export/csv")
        reader = csv.reader(io.StringIO(resp.text))
        rows = list(reader)
        assert len(rows) == 2

        # Find ATS Score column
        headers = rows[0]
        score_idx = headers.index("ATS Score")
        assert rows[1][score_idx] == "85.5"

    def test_export_csv_headers(self, client: TestClient) -> None:
        resp = client.get("/api/v1/jobs/export/csv")
        reader = csv.reader(io.StringIO(resp.text))
        headers = next(reader)
        expected = [
            "ID", "Company", "Position", "Status", "Source", "Source Detail",
            "Date Applied", "Location", "Work Type", "Salary Min", "Salary Max",
            "Job URL", "Resume Used", "ATS Score", "Notes",
        ]
        assert headers == expected


# ============================================================================
# 6. Contact CRUD API Tests
# ============================================================================

class TestContactCRUDAPI:
    """Test contact management endpoints."""

    def test_create_contact(self, client: TestClient) -> None:
        resp = client.post("/api/v1/contacts/", json={
            "name": "Alice Recruiter",
            "email": "alice@bigcorp.com",
            "company": "BigCorp",
            "role": "recruiter",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Alice Recruiter"
        assert data["role"] == "recruiter"
        assert data["id"] is not None

    def test_create_minimal_contact(self, client: TestClient) -> None:
        resp = client.post("/api/v1/contacts/", json={"name": "Bob"})
        assert resp.status_code == 201
        assert resp.json()["name"] == "Bob"

    def test_create_contact_empty_name(self, client: TestClient) -> None:
        resp = client.post("/api/v1/contacts/", json={"name": ""})
        assert resp.status_code == 422

    def test_list_contacts(self, client: TestClient, db_session: Session) -> None:
        _create_contact(db_session, name="Alice")
        _create_contact(db_session, name="Bob", email="bob@co.com")

        resp = client.get("/api/v1/contacts/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2

    def test_list_contacts_filter_by_company(self, client: TestClient, db_session: Session) -> None:
        _create_contact(db_session, name="Alice", company="Acme")
        _create_contact(db_session, name="Bob", company="BigCorp")

        resp = client.get("/api/v1/contacts/", params={"company": "Acme"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["contacts"][0]["company"] == "Acme"

    def test_list_contacts_search(self, client: TestClient, db_session: Session) -> None:
        _create_contact(db_session, name="Alice Smith", email="alice@co.com")
        _create_contact(db_session, name="Bob Jones", email="bob@co.com")

        resp = client.get("/api/v1/contacts/", params={"search": "Alice"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_get_contact(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session)
        resp = client.get(f"/api/v1/contacts/{contact.id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == contact.id

    def test_get_contact_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/contacts/9999")
        assert resp.status_code == 404

    def test_update_contact(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session, name="Old Name")
        resp = client.put(f"/api/v1/contacts/{contact.id}", json={"name": "New Name"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "New Name"

    def test_update_contact_role(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session, role="recruiter")
        resp = client.put(f"/api/v1/contacts/{contact.id}", json={"role": "hiring_manager"})
        assert resp.status_code == 200
        assert resp.json()["role"] == "hiring_manager"

    def test_update_contact_not_found(self, client: TestClient) -> None:
        resp = client.put("/api/v1/contacts/9999", json={"name": "Test"})
        assert resp.status_code == 404

    def test_delete_contact(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session)
        resp = client.delete(f"/api/v1/contacts/{contact.id}")
        assert resp.status_code == 204

        resp = client.get(f"/api/v1/contacts/{contact.id}")
        assert resp.status_code == 404

    def test_delete_contact_not_found(self, client: TestClient) -> None:
        resp = client.delete("/api/v1/contacts/9999")
        assert resp.status_code == 404


class TestContactJobLinking:
    """Test linking contacts to jobs."""

    def test_link_contact_to_job(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session)
        job = _create_job(db_session)

        resp = client.post("/api/v1/contacts/link", json={
            "contact_id": contact.id,
            "job_id": job.id,
        })
        assert resp.status_code == 201

    def test_link_duplicate(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session)
        job = _create_job(db_session)

        client.post("/api/v1/contacts/link", json={
            "contact_id": contact.id, "job_id": job.id,
        })
        # Linking again should fail
        resp = client.post("/api/v1/contacts/link", json={
            "contact_id": contact.id, "job_id": job.id,
        })
        assert resp.status_code == 409

    def test_link_nonexistent_contact(self, client: TestClient, db_session: Session) -> None:
        job = _create_job(db_session)
        resp = client.post("/api/v1/contacts/link", json={
            "contact_id": 9999, "job_id": job.id,
        })
        assert resp.status_code == 404

    def test_link_nonexistent_job(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session)
        resp = client.post("/api/v1/contacts/link", json={
            "contact_id": contact.id, "job_id": 9999,
        })
        assert resp.status_code == 404

    def test_unlink_contact_from_job(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session)
        job = _create_job(db_session)

        # Link first
        client.post("/api/v1/contacts/link", json={
            "contact_id": contact.id, "job_id": job.id,
        })

        # Unlink via query params
        resp = client.delete(
            "/api/v1/contacts/link",
            params={"contact_id": contact.id, "job_id": job.id},
        )
        assert resp.status_code == 204

    def test_unlink_not_linked(self, client: TestClient, db_session: Session) -> None:
        contact = _create_contact(db_session)
        job = _create_job(db_session)

        resp = client.delete(
            "/api/v1/contacts/link",
            params={"contact_id": contact.id, "job_id": job.id},
        )
        assert resp.status_code == 404
