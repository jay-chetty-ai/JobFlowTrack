"""Main email monitoring orchestrator.

Runs on a schedule (default: every 5 minutes) using APScheduler.
Pipeline: fetch → classify → match → store → notify.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from db.database import get_session_factory
from db.models import Email as EmailModel
from email_agent.gmail_client import GmailClient, ParsedEmail, GmailClientError
from email_agent.classifier import classify_email, ClassificationResult, EmailCategory
from email_agent.job_matcher import match_email_to_job, MatchResult
from email_agent.notifier import send_notification, should_notify

logger = logging.getLogger(__name__)

# State file for persisting last poll timestamp
_STATE_FILE = Path(__file__).resolve().parent.parent / "config" / "email_monitor_state.json"

# Default poll interval in minutes
DEFAULT_POLL_INTERVAL = 5


class EmailMonitor:
    """Main email monitoring agent.

    Orchestrates the full pipeline:
    1. Fetch new emails from Gmail
    2. Classify each email
    3. Match to existing job applications
    4. Store in database
    5. Send WhatsApp notifications

    Uses APScheduler for periodic polling.
    """

    def __init__(
        self,
        gmail_client: GmailClient | None = None,
        llm_provider: Any = None,
        poll_interval: int = DEFAULT_POLL_INTERVAL,
        state_file: str | Path | None = None,
    ):
        self._gmail = gmail_client or GmailClient()
        self._provider = llm_provider
        self._poll_interval = poll_interval
        self._state_file = Path(state_file) if state_file else _STATE_FILE
        self._scheduler: BackgroundScheduler | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        """Start the email monitoring scheduler.

        Connects to Gmail and begins periodic polling.
        """
        if self._running:
            logger.warning("Email monitor is already running")
            return

        logger.info("Starting email monitor...")

        # Connect to Gmail
        try:
            self._gmail.connect()
        except Exception as e:
            logger.error(f"Failed to connect Gmail: {e}")
            raise

        # Set up scheduler
        self._scheduler = BackgroundScheduler()
        self._scheduler.add_job(
            self._poll_and_process,
            "interval",
            minutes=self._poll_interval,
            id="email_poll",
            name="Email polling job",
            max_instances=1,  # Prevent overlapping polls
        )
        self._scheduler.start()
        self._running = True

        logger.info(
            f"Email monitor started (polling every {self._poll_interval} minutes)"
        )

        # Run first poll immediately
        self._poll_and_process()

    def stop(self) -> None:
        """Stop the email monitoring scheduler gracefully."""
        if not self._running:
            return

        logger.info("Stopping email monitor...")
        if self._scheduler:
            self._scheduler.shutdown(wait=True)
            self._scheduler = None
        self._running = False
        logger.info("Email monitor stopped")

    def _poll_and_process(self) -> int:
        """Execute one poll cycle: fetch → classify → match → store → notify.

        Returns:
            Number of new emails processed.
        """
        logger.info("Starting email poll cycle...")
        last_poll = self._load_last_poll_time()

        try:
            emails = self._gmail.fetch_new_emails(
                since_timestamp=last_poll,
                max_results=50,
            )
        except GmailClientError as e:
            logger.error(f"Failed to fetch emails: {e}")
            return 0

        if not emails:
            logger.info("No new emails found")
            self._save_last_poll_time(datetime.now(timezone.utc))
            return 0

        logger.info(f"Fetched {len(emails)} emails to process")

        processed = 0
        session_factory = get_session_factory()
        db = session_factory()

        try:
            for email in emails:
                try:
                    if self._process_single_email(email, db):
                        processed += 1
                except Exception as e:
                    logger.error(f"Error processing email {email.message_id}: {e}")
                    db.rollback()

            db.commit()
        finally:
            db.close()

        self._save_last_poll_time(datetime.now(timezone.utc))
        logger.info(f"Poll cycle complete: {processed}/{len(emails)} emails processed")
        return processed

    def _process_single_email(self, email: ParsedEmail, db: Session) -> bool:
        """Process a single email through the full pipeline.

        Returns True if the email was new and processed, False if duplicate.
        """
        # Dedup check — skip if message_id already in DB
        existing = (
            db.query(EmailModel)
            .filter(EmailModel.message_id == email.message_id)
            .first()
        )
        if existing:
            logger.debug(f"Skipping duplicate email: {email.message_id}")
            return False

        # Classify
        classification = classify_email(
            from_address=email.from_address,
            subject=email.subject,
            body=email.body_full,
            provider=self._provider,
        )
        logger.info(
            f"Classified '{email.subject}' as {classification.category.value} "
            f"(confidence: {classification.confidence:.2f})"
        )

        # Match to job
        match_result = match_email_to_job(
            from_address=email.from_address,
            subject=email.subject,
            thread_id=email.thread_id,
            db=db,
        )

        # Store in DB
        db_email = EmailModel(
            job_id=match_result.job_id,
            message_id=email.message_id,
            thread_id=email.thread_id,
            from_address=email.from_address,
            from_name=email.from_name,
            subject=email.subject,
            body_preview=email.body_preview,
            body_full=email.body_full,
            received_at=email.received_at,
            email_type=classification.category.value,
            is_read=False,
            notified=False,
        )
        db.add(db_email)
        db.flush()  # Get the ID

        # Notify via WhatsApp
        if should_notify(classification.category):
            notified = send_notification(
                category=classification.category,
                from_name=email.from_name,
                from_address=email.from_address,
                subject=email.subject,
                body_preview=email.body_preview,
                received_at=email.received_at,
                company=match_result.job_company or "Unknown",
                position=match_result.job_position or "Unknown",
            )
            db_email.notified = notified

        return True

    def process_emails_manually(self, emails: list[ParsedEmail]) -> int:
        """Process a list of emails manually (for testing or one-off runs).

        Args:
            emails: List of ParsedEmail objects to process.

        Returns:
            Number of emails successfully processed.
        """
        session_factory = get_session_factory()
        db = session_factory()
        processed = 0

        try:
            for email in emails:
                try:
                    if self._process_single_email(email, db):
                        processed += 1
                except Exception as e:
                    logger.error(f"Error processing email {email.message_id}: {e}")
                    db.rollback()
            db.commit()
        finally:
            db.close()

        return processed

    def _load_last_poll_time(self) -> datetime | None:
        """Load the last poll timestamp from state file."""
        try:
            if self._state_file.exists():
                data = json.loads(self._state_file.read_text())
                ts = data.get("last_poll_time")
                if ts:
                    return datetime.fromisoformat(ts)
        except Exception as e:
            logger.warning(f"Failed to load last poll time: {e}")
        return None

    def _save_last_poll_time(self, timestamp: datetime) -> None:
        """Save the last poll timestamp to state file."""
        try:
            self._state_file.parent.mkdir(parents=True, exist_ok=True)
            data = {"last_poll_time": timestamp.isoformat()}
            self._state_file.write_text(json.dumps(data))
        except Exception as e:
            logger.warning(f"Failed to save last poll time: {e}")
