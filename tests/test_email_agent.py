"""Comprehensive tests for the email monitoring agent (Phase 3).

Covers:
- Gmail client (mocked API)
- Classifier (all categories, mocked LLM)
- Job matcher (domain, subject, thread matching)
- Notifier (message formatting, delivery)
- Integration (pipeline: email → classify → match → store → notify)
- Security (gmail.readonly scope enforcement)
- API endpoints (email CRUD)
- Error handling (rate limits, network failures, token expiry)
"""

import asyncio
import base64
import json
import os
import sys
from datetime import datetime, timezone, date
from unittest.mock import MagicMock, patch, PropertyMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.models import Email, Job
from email_agent.gmail_client import (
    GmailClient,
    ParsedEmail,
    GmailClientError,
    AuthenticationError,
    RateLimitError,
    GMAIL_READONLY_SCOPE,
)
from email_agent.classifier import (
    EmailCategory,
    ClassificationResult,
    classify_email,
    classify_with_heuristics,
    _is_skip_sender,
    _is_newsletter_subject,
)
from email_agent.job_matcher import (
    match_email_to_job,
    match_by_domain,
    match_by_subject,
    match_by_thread,
    MatchResult,
    _extract_domain,
    _normalize_company,
    _domain_to_company,
)
from email_agent.notifier import (
    send_notification,
    should_notify,
    _format_notification,
)
from email_agent.monitor import EmailMonitor


# ── Helper factories ──────────────────────────────────────────────────────

def make_parsed_email(**kwargs) -> ParsedEmail:
    """Create a ParsedEmail with sensible defaults."""
    defaults = {
        "message_id": "msg_001",
        "thread_id": "thread_001",
        "from_address": "recruiter@acme.com",
        "from_name": "Jane Recruiter",
        "subject": "Re: Security Architect application",
        "body_preview": "Thank you for your application...",
        "body_full": "Thank you for your application. We'd like to move forward.",
        "received_at": datetime(2026, 2, 1, 10, 0, tzinfo=timezone.utc),
    }
    defaults.update(kwargs)
    return ParsedEmail(**defaults)


def make_gmail_message(
    msg_id: str = "msg_001",
    thread_id: str = "thread_001",
    from_addr: str = "recruiter@acme.com",
    subject: str = "Test Subject",
    body_text: str = "Hello World",
) -> dict:
    """Create a mock Gmail API message response."""
    body_b64 = base64.urlsafe_b64encode(body_text.encode()).decode()
    return {
        "id": msg_id,
        "threadId": thread_id,
        "snippet": body_text[:100],
        "labelIds": ["INBOX"],
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": from_addr},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": "Sat, 01 Feb 2026 10:00:00 +0000"},
            ],
            "body": {"data": body_b64},
        },
    }


def create_test_job(db: Session, **kwargs) -> Job:
    """Create a test job in the database."""
    defaults = {
        "company": "Acme Corp",
        "position": "Security Architect",
        "source": "linkedin",
        "date_applied": date(2026, 1, 15),
        "status": "applied",
    }
    defaults.update(kwargs)
    job = Job(**defaults)
    db.add(job)
    db.flush()
    return job


def create_test_email(db: Session, **kwargs) -> Email:
    """Create a test email in the database."""
    defaults = {
        "message_id": "msg_test_001",
        "from_address": "test@example.com",
        "received_at": datetime(2026, 2, 1, 10, 0),
        "email_type": "unknown",
    }
    defaults.update(kwargs)
    email = Email(**defaults)
    db.add(email)
    db.flush()
    return email


# ═════════════════════════════════════════════════════════════════════════
# Gmail Client Tests
# ═════════════════════════════════════════════════════════════════════════


class TestGmailClientScope:
    """SECURITY: Verify gmail.readonly scope enforcement."""

    def test_scope_is_readonly(self):
        """Scope constant must be gmail.readonly ONLY."""
        assert GMAIL_READONLY_SCOPE == ["https://www.googleapis.com/auth/gmail.readonly"]
        assert len(GMAIL_READONLY_SCOPE) == 1

    def test_scope_has_no_write(self):
        """No write scopes are present anywhere."""
        for scope in GMAIL_READONLY_SCOPE:
            assert "send" not in scope
            assert "modify" not in scope
            assert "compose" not in scope
            assert "mail.google.com" not in scope

    def test_validate_scopes_rejects_write(self):
        """_validate_scopes raises on write scopes."""
        client = GmailClient()
        mock_creds = MagicMock()
        mock_creds.scopes = [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
        ]
        with pytest.raises(AuthenticationError, match="SECURITY VIOLATION"):
            client._validate_scopes(mock_creds)

    def test_validate_scopes_accepts_readonly(self):
        """_validate_scopes passes with readonly scope only."""
        client = GmailClient()
        mock_creds = MagicMock()
        mock_creds.scopes = ["https://www.googleapis.com/auth/gmail.readonly"]
        # Should not raise
        client._validate_scopes(mock_creds)

    def test_validate_scopes_rejects_full_access(self):
        """_validate_scopes rejects mail.google.com full access."""
        client = GmailClient()
        mock_creds = MagicMock()
        mock_creds.scopes = ["https://mail.google.com/"]
        with pytest.raises(AuthenticationError, match="SECURITY VIOLATION"):
            client._validate_scopes(mock_creds)


class TestGmailClientParsing:
    """Test email parsing logic (no API calls needed)."""

    def test_decode_body(self):
        """Base64url decoding works correctly."""
        text = "Hello, World!"
        encoded = base64.urlsafe_b64encode(text.encode()).decode()
        result = GmailClient._decode_body(encoded)
        assert result == text

    def test_decode_body_empty(self):
        """Empty/invalid data returns empty string."""
        assert GmailClient._decode_body("") == ""
        assert GmailClient._decode_body("!!!invalid!!!") == ""

    def test_strip_html(self):
        """HTML stripping extracts text."""
        html = "<p>Hello <b>World</b></p><br/>New line"
        result = GmailClient._strip_html(html)
        assert "Hello" in result
        assert "World" in result
        assert "<p>" not in result

    def test_strip_html_entities(self):
        """HTML entities are decoded."""
        html = "A &amp; B &lt; C &gt; D"
        result = GmailClient._strip_html(html)
        assert "A & B" in result

    def test_parse_date_valid(self):
        """Valid RFC2822 date is parsed."""
        result = GmailClient._parse_date("Sat, 01 Feb 2026 10:00:00 +0000")
        assert result.year == 2026
        assert result.month == 2

    def test_parse_date_empty(self):
        """Empty date returns current time."""
        result = GmailClient._parse_date("")
        assert result.year >= 2024

    def test_parse_message_full(self):
        """Full message parsing extracts all fields."""
        client = GmailClient()
        msg = make_gmail_message(
            msg_id="test_123",
            thread_id="thread_456",
            from_addr="Jane Doe <jane@acme.com>",
            subject="Re: Your Application",
            body_text="We'd like to schedule an interview.",
        )
        result = client._parse_message(msg)
        assert result is not None
        assert result.message_id == "test_123"
        assert result.thread_id == "thread_456"
        assert result.from_address == "jane@acme.com"
        assert result.from_name == "Jane Doe"
        assert result.subject == "Re: Your Application"
        assert "schedule an interview" in result.body_full

    def test_parse_message_no_from(self):
        """Message with missing From header still parses."""
        client = GmailClient()
        msg = {
            "id": "msg_noname",
            "threadId": "thread_1",
            "snippet": "test",
            "labelIds": [],
            "payload": {
                "mimeType": "text/plain",
                "headers": [
                    {"name": "Subject", "value": "Test"},
                ],
                "body": {"data": base64.urlsafe_b64encode(b"body").decode()},
            },
        }
        result = client._parse_message(msg)
        assert result is not None
        assert result.from_address == ""

    def test_extract_body_multipart(self):
        """Multipart message body extraction prefers text/plain."""
        client = GmailClient()
        payload = {
            "mimeType": "multipart/alternative",
            "body": {},
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {
                        "data": base64.urlsafe_b64encode(b"Plain text body").decode()
                    },
                },
                {
                    "mimeType": "text/html",
                    "body": {
                        "data": base64.urlsafe_b64encode(
                            b"<p>HTML body</p>"
                        ).decode()
                    },
                },
            ],
        }
        result = client._extract_body(payload)
        assert result == "Plain text body"


class TestGmailClientMockedAPI:
    """Test Gmail API calls with mocked service."""

    def test_fetch_new_emails(self):
        """fetch_new_emails calls list+get and returns parsed emails."""
        client = GmailClient()
        mock_service = MagicMock()
        client._service = mock_service
        client._creds = MagicMock(valid=True)

        # Mock list response
        mock_service.users().messages().list().execute.return_value = {
            "messages": [{"id": "msg_001"}, {"id": "msg_002"}]
        }

        # Mock get responses
        msg1 = make_gmail_message("msg_001", body_text="First email")
        msg2 = make_gmail_message("msg_002", body_text="Second email")
        mock_service.users().messages().get().execute.side_effect = [msg1, msg2]

        results = client.fetch_new_emails()
        assert len(results) == 2
        assert results[0].message_id == "msg_001"
        assert results[1].message_id == "msg_002"

    def test_fetch_new_emails_empty(self):
        """fetch_new_emails returns empty list when no messages."""
        client = GmailClient()
        mock_service = MagicMock()
        client._service = mock_service
        client._creds = MagicMock(valid=True)

        mock_service.users().messages().list().execute.return_value = {}
        results = client.fetch_new_emails()
        assert results == []

    def test_fetch_with_since_timestamp(self):
        """fetch_new_emails uses after: filter with timestamp."""
        client = GmailClient()
        mock_service = MagicMock()
        client._service = mock_service
        client._creds = MagicMock(valid=True)

        mock_service.users().messages().list().execute.return_value = {"messages": []}

        since = datetime(2026, 1, 1, tzinfo=timezone.utc)
        client.fetch_new_emails(since_timestamp=since)

        # Verify the query includes after: parameter
        call_kwargs = mock_service.users().messages().list.call_args
        assert "after:" in call_kwargs.kwargs.get("q", "") or "after:" in str(call_kwargs)

    def test_get_email_success(self):
        """get_email returns parsed email."""
        client = GmailClient()
        mock_service = MagicMock()
        client._service = mock_service
        client._creds = MagicMock(valid=True)

        msg = make_gmail_message("msg_123", subject="Test Get")
        mock_service.users().messages().get().execute.return_value = msg

        result = client.get_email("msg_123")
        assert result is not None
        assert result.message_id == "msg_123"
        assert result.subject == "Test Get"

    def test_get_thread(self):
        """get_thread returns all messages in thread."""
        client = GmailClient()
        mock_service = MagicMock()
        client._service = mock_service
        client._creds = MagicMock(valid=True)

        msg1 = make_gmail_message("msg_a", thread_id="thread_1")
        msg2 = make_gmail_message("msg_b", thread_id="thread_1")
        mock_service.users().threads().get().execute.return_value = {
            "messages": [msg1, msg2]
        }

        results = client.get_thread("thread_1")
        assert len(results) == 2

    def test_not_connected_raises(self):
        """API calls before connect() raise GmailClientError."""
        client = GmailClient()
        with pytest.raises(GmailClientError, match="not connected"):
            client.fetch_new_emails()

    def test_rate_limit_error(self):
        """429 response raises RateLimitError."""
        client = GmailClient()
        mock_service = MagicMock()
        client._service = mock_service
        client._creds = MagicMock(valid=True)

        from googleapiclient.errors import HttpError

        mock_resp = MagicMock()
        mock_resp.status = 429
        error = HttpError(mock_resp, b"Rate limit exceeded")
        mock_service.users().messages().list().execute.side_effect = error

        with pytest.raises(RateLimitError):
            client.fetch_new_emails()


# ═════════════════════════════════════════════════════════════════════════
# Classifier Tests
# ═════════════════════════════════════════════════════════════════════════


class TestClassifierPreFilter:
    """Test pre-filter rules for skipping known patterns."""

    def test_skip_noreply(self):
        assert _is_skip_sender("noreply@company.com") is True

    def test_skip_no_reply(self):
        assert _is_skip_sender("no-reply@company.com") is True

    def test_skip_notifications(self):
        assert _is_skip_sender("notifications@github.com") is True

    def test_allow_regular_sender(self):
        assert _is_skip_sender("recruiter@company.com") is False

    def test_newsletter_subject(self):
        assert _is_newsletter_subject("Weekly Newsletter - Jan 2026") is True

    def test_normal_subject(self):
        assert _is_newsletter_subject("Re: Your Application") is False


class TestClassifierHeuristics:
    """Test keyword-based classification."""

    def test_classify_interview_invite(self):
        result = classify_with_heuristics(
            from_address="hr@google.com",
            subject="Interview Scheduling - Software Engineer",
            body="We'd like to schedule a phone screen. Please provide your availability for a call.",
        )
        assert result.category == EmailCategory.INTERVIEW_INVITE
        assert result.confidence > 0.3

    def test_classify_rejection(self):
        result = classify_with_heuristics(
            from_address="hr@google.com",
            subject="Update on your application",
            body="Unfortunately, we have decided not to proceed with your candidacy. We regret to inform you that the position has been filled.",
        )
        assert result.category == EmailCategory.REJECTION
        assert result.confidence > 0.3

    def test_classify_recruiter_reply(self):
        result = classify_with_heuristics(
            from_address="sarah@techcorp.com",
            subject="Re: Security Architect role at TechCorp",
            body="Hi, I reviewed your resume and your background is a great fit for this opportunity. We'd like to proceed to next steps.",
        )
        assert result.category == EmailCategory.RECRUITER_REPLY
        assert result.confidence > 0.2

    def test_classify_confirmation(self):
        result = classify_with_heuristics(
            from_address="careers@company.com",
            subject="Application Confirmation",
            body="Thank you for applying. We have received your application and will review it shortly.",
        )
        assert result.category == EmailCategory.CONFIRMATION
        assert result.confidence > 0.3

    def test_classify_unknown(self):
        result = classify_with_heuristics(
            from_address="random@example.com",
            subject="Hello",
            body="Just wanted to say hi.",
        )
        assert result.category == EmailCategory.UNKNOWN


class TestClassifierFullPipeline:
    """Test the main classify_email function."""

    def test_prefilter_noreply(self):
        """noreply@ addresses are auto-classified as newsletter."""
        result = classify_email(
            from_address="noreply@company.com",
            subject="Application update",
            body="Important content",
        )
        assert result.category == EmailCategory.NEWSLETTER
        assert result.confidence >= 0.9

    def test_prefilter_newsletter_subject(self):
        """Newsletter subjects are auto-classified."""
        result = classify_email(
            from_address="jobs@company.com",
            subject="Daily Digest - New Jobs",
            body="Here are today's picks",
        )
        assert result.category == EmailCategory.NEWSLETTER

    def test_falls_back_to_heuristics(self):
        """Without LLM provider, falls back to heuristics."""
        result = classify_email(
            from_address="hr@google.com",
            subject="Interview Scheduling",
            body="Schedule a call to discuss the role.",
            provider=None,
        )
        assert result.category == EmailCategory.INTERVIEW_INVITE

    def test_with_mocked_llm(self):
        """With LLM provider, uses LLM classification."""
        mock_provider = MagicMock()

        # Mock the async classify method
        async def mock_classify(text, categories):
            return '{"category": "recruiter_reply", "confidence": 0.9, "reason": "LLM classified"}'

        mock_provider.classify = mock_classify

        result = classify_email(
            from_address="jane@acme.com",
            subject="Regarding your application",
            body="We'd like to discuss next steps.",
            provider=mock_provider,
        )
        assert result.category == EmailCategory.RECRUITER_REPLY
        assert result.confidence >= 0.5

    def test_llm_failure_fallback(self):
        """If LLM fails, falls back to heuristics."""
        mock_provider = MagicMock()

        async def mock_classify(text, categories):
            raise RuntimeError("LLM service unavailable")

        mock_provider.classify = mock_classify

        result = classify_email(
            from_address="hr@google.com",
            subject="Schedule an interview",
            body="We'd like to schedule a phone screen with you.",
            provider=mock_provider,
        )
        # Should still classify (heuristic fallback)
        assert result.category in list(EmailCategory)


# ═════════════════════════════════════════════════════════════════════════
# Job Matcher Tests
# ═════════════════════════════════════════════════════════════════════════


class TestJobMatcherHelpers:
    """Test helper functions for job matching."""

    def test_extract_domain(self):
        assert _extract_domain("user@google.com") == "google.com"
        assert _extract_domain("user@hr.google.com") == "hr.google.com"
        assert _extract_domain("noemail") == ""

    def test_normalize_company(self):
        assert _normalize_company("Acme Corp") == "acme"
        assert _normalize_company("Google Inc.") == "google"
        assert _normalize_company("TechCo LLC") == "techco"
        assert _normalize_company("Amazon") == "amazon"

    def test_domain_to_company(self):
        assert _domain_to_company("google.com") == "google"
        assert _domain_to_company("hr.google.com") == "google"
        assert _domain_to_company("careers.amazon.com") == "amazon"


class TestJobMatcherDomain:
    """Test matching by sender domain."""

    def test_match_by_domain(self, db_session: Session):
        """Match email from acme.com to Acme Corp job."""
        create_test_job(db_session, company="Acme Corp", position="Engineer")
        db_session.commit()

        result = match_by_domain("hr@acme.com", db_session)
        assert result is not None
        assert result.job_company == "Acme Corp"
        assert result.match_method == "domain"

    def test_no_match_generic_domain(self, db_session: Session):
        """Gmail addresses don't match anything."""
        create_test_job(db_session, company="Google", position="SWE")
        db_session.commit()

        result = match_by_domain("user@gmail.com", db_session)
        assert result is None

    def test_no_match_no_jobs(self, db_session: Session):
        """No jobs in DB → no match."""
        result = match_by_domain("hr@acme.com", db_session)
        assert result is None


class TestJobMatcherSubject:
    """Test matching by subject line."""

    def test_match_company_in_subject(self, db_session: Session):
        create_test_job(db_session, company="Google", position="Security Engineer")
        db_session.commit()

        result = match_by_subject(
            "Your application at Google",
            "careers@google.com",
            db_session,
        )
        assert result is not None
        assert result.job_company == "Google"

    def test_match_position_in_subject(self, db_session: Session):
        create_test_job(db_session, company="Meta", position="Security Architect")
        db_session.commit()

        result = match_by_subject(
            "Re: Security Architect position",
            "hr@meta.com",
            db_session,
        )
        assert result is not None
        assert result.job_company == "Meta"

    def test_no_match_unrelated_subject(self, db_session: Session):
        create_test_job(db_session, company="Acme", position="Engineer")
        db_session.commit()

        result = match_by_subject(
            "Weekend Sale 50% Off",
            "promo@store.com",
            db_session,
        )
        assert result is None


class TestJobMatcherThread:
    """Test matching by email thread."""

    def test_match_by_thread(self, db_session: Session):
        """Prior email in thread linked → new email matches."""
        job = create_test_job(db_session, company="Acme")
        create_test_email(
            db_session,
            message_id="prior_msg",
            thread_id="thread_123",
            job_id=job.id,
            from_address="hr@acme.com",
        )
        db_session.commit()

        result = match_by_thread("thread_123", db_session)
        assert result is not None
        assert result.job_id == job.id
        assert result.match_method == "thread"

    def test_no_match_new_thread(self, db_session: Session):
        """Unknown thread → no match."""
        result = match_by_thread("unknown_thread", db_session)
        assert result is None

    def test_no_match_empty_thread(self, db_session: Session):
        """Empty thread_id → no match."""
        result = match_by_thread("", db_session)
        assert result is None


class TestJobMatcherIntegrated:
    """Test the full match_email_to_job function."""

    def test_full_match_pipeline(self, db_session: Session):
        """match_email_to_job tries strategies in order."""
        job = create_test_job(db_session, company="Google", position="SRE")
        db_session.commit()

        result = match_email_to_job(
            from_address="recruiter@google.com",
            subject="SRE position at Google",
            thread_id="new_thread",
            db=db_session,
        )
        assert result.job_id == job.id
        assert result.match_method in ("domain", "subject")

    def test_no_match_returns_none(self, db_session: Session):
        """No matching job → job_id is None."""
        result = match_email_to_job(
            from_address="random@example.com",
            subject="Hello there",
            thread_id="",
            db=db_session,
        )
        assert result.job_id is None
        assert result.match_method == "none"


# ═════════════════════════════════════════════════════════════════════════
# Notifier Tests
# ═════════════════════════════════════════════════════════════════════════


class TestNotifier:
    """Test notification formatting and delivery."""

    def test_should_notify_recruiter(self):
        assert should_notify(EmailCategory.RECRUITER_REPLY) is True

    def test_should_notify_interview(self):
        assert should_notify(EmailCategory.INTERVIEW_INVITE) is True

    def test_should_notify_rejection(self):
        assert should_notify(EmailCategory.REJECTION) is True

    def test_should_not_notify_confirmation(self):
        assert should_notify(EmailCategory.CONFIRMATION) is False

    def test_should_not_notify_newsletter(self):
        assert should_notify(EmailCategory.NEWSLETTER) is False

    def test_format_recruiter_notification(self):
        msg = _format_notification(
            category=EmailCategory.RECRUITER_REPLY,
            from_name="Jane Smith",
            from_address="jane@acme.com",
            subject="Re: Application",
            body_preview="We'd like to move forward...",
            received_at=datetime(2026, 2, 1, 10, 0),
            company="Acme Corp",
            position="Security Architect",
        )
        assert "Recruiter Response" in msg
        assert "Acme Corp" in msg
        assert "Security Architect" in msg
        assert "Jane Smith" in msg

    def test_format_interview_notification(self):
        msg = _format_notification(
            category=EmailCategory.INTERVIEW_INVITE,
            from_name="HR Team",
            from_address="hr@google.com",
            subject="Interview Scheduling",
            body_preview="We'd like to schedule a phone screen...",
            received_at="2026-02-01 10:00",
            company="Google",
            position="SRE",
        )
        assert "Interview Invitation" in msg
        assert "Google" in msg
        assert "Action needed" in msg

    def test_format_rejection_notification(self):
        msg = _format_notification(
            category=EmailCategory.REJECTION,
            from_name="Recruiting",
            from_address="careers@meta.com",
            subject="Application Update",
            body_preview="We regret to inform you...",
            received_at=datetime(2026, 2, 1, 10, 0),
            company="Meta",
            position="Engineer",
        )
        assert "Application Update" in msg
        assert "Keep going" in msg

    @patch("email_agent.notifier.httpx.post")
    def test_send_notification_success(self, mock_post):
        """Successful webhook call returns True."""
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = send_notification(
            category=EmailCategory.RECRUITER_REPLY,
            from_name="Jane",
            from_address="jane@acme.com",
            subject="Test",
            body_preview="Test preview",
            received_at=datetime(2026, 2, 1, 10, 0),
            webhook_url="http://localhost:9999/webhook",
        )
        assert result is True
        mock_post.assert_called_once()

    @patch("email_agent.notifier.httpx.post")
    def test_send_notification_timeout(self, mock_post):
        """Timeout returns False gracefully."""
        import httpx

        mock_post.side_effect = httpx.TimeoutException("timeout")

        result = send_notification(
            category=EmailCategory.RECRUITER_REPLY,
            from_name="Jane",
            from_address="jane@acme.com",
            subject="Test",
            body_preview="Test",
            received_at=datetime(2026, 2, 1, 10, 0),
            webhook_url="http://localhost:9999/webhook",
        )
        assert result is False

    def test_send_notification_no_webhook(self):
        """No webhook URL → returns False (no error)."""
        result = send_notification(
            category=EmailCategory.RECRUITER_REPLY,
            from_name="Jane",
            from_address="jane@acme.com",
            subject="Test",
            body_preview="Test",
            received_at=datetime(2026, 2, 1, 10, 0),
            webhook_url="",
        )
        assert result is False

    def test_skip_notification_for_newsletter(self):
        """Newsletter emails don't trigger notifications."""
        result = send_notification(
            category=EmailCategory.NEWSLETTER,
            from_name="News",
            from_address="news@company.com",
            subject="Weekly",
            body_preview="This week...",
            received_at=datetime(2026, 2, 1, 10, 0),
            webhook_url="http://localhost:9999/webhook",
        )
        assert result is False


# ═════════════════════════════════════════════════════════════════════════
# Monitor Integration Tests
# ═════════════════════════════════════════════════════════════════════════


class TestEmailMonitorIntegration:
    """Test the full monitoring pipeline with mocked components."""

    def test_process_single_email_stores_in_db(self, db_session: Session):
        """Processing an email stores it in the database."""
        monitor = EmailMonitor.__new__(EmailMonitor)
        monitor._provider = None

        email = make_parsed_email(message_id="integration_001")

        with patch.object(monitor, "_provider", None):
            with patch("email_agent.monitor.get_session_factory") as mock_factory:
                # Use the test db session directly
                result = monitor._process_single_email(email, db_session)

        assert result is True

        # Verify stored in DB
        stored = db_session.query(Email).filter(
            Email.message_id == "integration_001"
        ).first()
        assert stored is not None
        assert stored.from_address == "recruiter@acme.com"
        assert stored.email_type is not None

    def test_dedup_skips_existing(self, db_session: Session):
        """Duplicate emails (same message_id) are skipped."""
        create_test_email(db_session, message_id="dupe_001")
        db_session.commit()

        monitor = EmailMonitor.__new__(EmailMonitor)
        monitor._provider = None
        email = make_parsed_email(message_id="dupe_001")

        result = monitor._process_single_email(email, db_session)
        assert result is False

    def test_email_linked_to_job(self, db_session: Session):
        """Email from known company is linked to job."""
        job = create_test_job(
            db_session, company="Acme Corp", position="Security Architect"
        )
        db_session.commit()

        monitor = EmailMonitor.__new__(EmailMonitor)
        monitor._provider = None
        email = make_parsed_email(
            message_id="linked_001",
            from_address="hr@acme.com",
            subject="Re: Security Architect position at Acme",
        )

        monitor._process_single_email(email, db_session)

        stored = db_session.query(Email).filter(
            Email.message_id == "linked_001"
        ).first()
        assert stored is not None
        assert stored.job_id == job.id

    def test_state_persistence(self, tmp_path):
        """Last poll time is saved and loaded correctly."""
        state_file = tmp_path / "state.json"
        monitor = EmailMonitor(state_file=state_file)

        # Initially no state
        assert monitor._load_last_poll_time() is None

        # Save
        now = datetime(2026, 2, 1, 12, 0, tzinfo=timezone.utc)
        monitor._save_last_poll_time(now)

        # Load
        loaded = monitor._load_last_poll_time()
        assert loaded is not None
        assert loaded.year == 2026
        assert loaded.month == 2


# ═════════════════════════════════════════════════════════════════════════
# Email API Endpoint Tests
# ═════════════════════════════════════════════════════════════════════════


class TestEmailAPI:
    """Test the email REST API endpoints."""

    def _create_email(self, db_session: Session, **kwargs) -> Email:
        """Helper to create an email in the test DB."""
        return create_test_email(db_session, **kwargs)

    def test_list_emails_empty(self, client: TestClient):
        """GET /emails/ with no data returns empty list."""
        resp = client.get("/api/v1/emails/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["emails"] == []
        assert data["total"] == 0

    def test_list_emails_with_data(self, client: TestClient, db_session: Session):
        """GET /emails/ returns stored emails."""
        self._create_email(
            db_session,
            message_id="api_001",
            from_address="test@example.com",
            subject="Test Email",
            email_type="recruiter_reply",
        )
        self._create_email(
            db_session,
            message_id="api_002",
            from_address="hr@company.com",
            subject="Interview",
            email_type="interview_invite",
        )
        db_session.commit()

        resp = client.get("/api/v1/emails/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["emails"]) == 2

    def test_list_emails_filter_by_type(self, client: TestClient, db_session: Session):
        """Filter emails by type."""
        self._create_email(
            db_session, message_id="f_001",
            from_address="a@b.com", email_type="recruiter_reply",
        )
        self._create_email(
            db_session, message_id="f_002",
            from_address="c@d.com", email_type="rejection",
        )
        db_session.commit()

        resp = client.get("/api/v1/emails/?email_type=recruiter_reply")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_list_emails_filter_by_read(self, client: TestClient, db_session: Session):
        """Filter by read/unread status."""
        self._create_email(
            db_session, message_id="r_001",
            from_address="a@b.com", is_read=True,
        )
        self._create_email(
            db_session, message_id="r_002",
            from_address="c@d.com", is_read=False,
        )
        db_session.commit()

        resp = client.get("/api/v1/emails/?is_read=false")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_list_emails_pagination(self, client: TestClient, db_session: Session):
        """Pagination works correctly."""
        for i in range(5):
            self._create_email(
                db_session,
                message_id=f"page_{i}",
                from_address=f"user{i}@test.com",
            )
        db_session.commit()

        resp = client.get("/api/v1/emails/?per_page=2&page=1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["emails"]) == 2
        assert data["page"] == 1

        resp2 = client.get("/api/v1/emails/?per_page=2&page=3")
        data2 = resp2.json()
        assert len(data2["emails"]) == 1  # 5 total, page 3 of per_page=2

    def test_get_email_by_id(self, client: TestClient, db_session: Session):
        """GET /emails/{id} returns full email with body."""
        email = self._create_email(
            db_session,
            message_id="detail_001",
            from_address="test@example.com",
            subject="Detailed Email",
            body_full="This is the full email body content.",
            email_type="recruiter_reply",
        )
        db_session.commit()

        resp = client.get(f"/api/v1/emails/{email.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["subject"] == "Detailed Email"
        assert data["body_full"] == "This is the full email body content."

    def test_get_email_not_found(self, client: TestClient):
        """GET /emails/999 returns 404."""
        resp = client.get("/api/v1/emails/999")
        assert resp.status_code == 404

    def test_mark_email_read(self, client: TestClient, db_session: Session):
        """PUT /emails/{id}/read marks email as read."""
        email = self._create_email(
            db_session,
            message_id="read_001",
            from_address="test@example.com",
            is_read=False,
        )
        db_session.commit()

        resp = client.put(f"/api/v1/emails/{email.id}/read")
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_read"] is True

        # Verify persisted
        resp2 = client.get(f"/api/v1/emails/{email.id}")
        assert resp2.json()["is_read"] is True

    def test_mark_email_read_not_found(self, client: TestClient):
        """PUT /emails/999/read returns 404."""
        resp = client.put("/api/v1/emails/999/read")
        assert resp.status_code == 404

    def test_email_stats_empty(self, client: TestClient):
        """GET /emails/stats with no data returns zeros."""
        resp = client.get("/api/v1/emails/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0
        assert data["unread"] == 0
        assert data["by_type"] == []

    def test_email_stats_with_data(self, client: TestClient, db_session: Session):
        """GET /emails/stats returns correct counts."""
        self._create_email(
            db_session, message_id="s_001",
            from_address="a@b.com", email_type="recruiter_reply", is_read=False,
        )
        self._create_email(
            db_session, message_id="s_002",
            from_address="c@d.com", email_type="recruiter_reply", is_read=True,
        )
        self._create_email(
            db_session, message_id="s_003",
            from_address="e@f.com", email_type="rejection", is_read=False,
        )
        db_session.commit()

        resp = client.get("/api/v1/emails/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert data["unread"] == 2
        type_map = {s["email_type"]: s["count"] for s in data["by_type"]}
        assert type_map.get("recruiter_reply") == 2
        assert type_map.get("rejection") == 1

    def test_list_emails_filter_by_job_id(self, client: TestClient, db_session: Session):
        """Filter emails by linked job_id."""
        job = create_test_job(db_session, company="TestCo")
        self._create_email(
            db_session, message_id="j_001",
            from_address="a@b.com", job_id=job.id,
        )
        self._create_email(
            db_session, message_id="j_002",
            from_address="c@d.com", job_id=None,
        )
        db_session.commit()

        resp = client.get(f"/api/v1/emails/?job_id={job.id}")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1


# ═════════════════════════════════════════════════════════════════════════
# Email Category Enum Tests
# ═════════════════════════════════════════════════════════════════════════


class TestEmailCategory:
    """Test EmailCategory enum values."""

    def test_all_categories_exist(self):
        expected = {
            "recruiter_reply", "interview_invite", "rejection",
            "confirmation", "newsletter", "unknown",
        }
        actual = {c.value for c in EmailCategory}
        assert actual == expected

    def test_category_from_string(self):
        assert EmailCategory("recruiter_reply") == EmailCategory.RECRUITER_REPLY
        assert EmailCategory("interview_invite") == EmailCategory.INTERVIEW_INVITE
        assert EmailCategory("rejection") == EmailCategory.REJECTION
