"""Gmail API wrapper — READ-ONLY access only.

Handles OAuth2 authentication, token management, and email fetching.
ENFORCED: gmail.readonly scope ONLY. No send, modify, or delete.
"""

import base64
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parseaddr
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

# ── SECURITY: READ-ONLY SCOPE ONLY ──────────────────────────────────────
# This is the ONLY scope this application will ever request.
# NEVER add gmail.send, gmail.modify, gmail.compose, or any write scope.
GMAIL_READONLY_SCOPE = ["https://www.googleapis.com/auth/gmail.readonly"]

# Config paths (relative to project root)
_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
CREDENTIALS_FILE = _CONFIG_DIR / "gmail_credentials.json"
TOKEN_FILE = _CONFIG_DIR / "gmail_token.json"


@dataclass
class ParsedEmail:
    """Structured representation of a fetched email."""

    message_id: str
    thread_id: str
    from_address: str
    from_name: str
    subject: str
    body_preview: str
    body_full: str
    received_at: datetime
    snippet: str = ""
    labels: list[str] = field(default_factory=list)


class GmailClientError(Exception):
    """Base exception for Gmail client errors."""


class AuthenticationError(GmailClientError):
    """Raised when authentication fails."""


class RateLimitError(GmailClientError):
    """Raised when Gmail API rate limit is hit."""


class GmailClient:
    """Gmail API client with OAuth2 authentication.

    SECURITY: This client enforces gmail.readonly scope at code level.
    It will REFUSE to initialize with any write scopes.
    """

    def __init__(
        self,
        credentials_file: str | Path | None = None,
        token_file: str | Path | None = None,
    ):
        self._credentials_file = Path(credentials_file) if credentials_file else CREDENTIALS_FILE
        self._token_file = Path(token_file) if token_file else TOKEN_FILE
        self._service = None
        self._creds: Credentials | None = None

    @property
    def is_connected(self) -> bool:
        """Check if the client has a valid, authenticated service."""
        return self._service is not None and self._creds is not None and self._creds.valid

    def connect(self) -> Any:
        """Authenticate and build the Gmail service.

        Uses stored token if available and valid, otherwise initiates
        the OAuth2 flow (opens browser for user consent).

        Returns:
            The Gmail API service resource.

        Raises:
            AuthenticationError: If authentication fails.
            FileNotFoundError: If credentials file is missing.
        """
        try:
            creds = self._load_or_refresh_token()

            if not creds or not creds.valid:
                creds = self._run_oauth_flow()

            self._validate_scopes(creds)
            self._creds = creds
            self._service = build("gmail", "v1", credentials=creds)
            logger.info("Gmail client connected successfully (read-only)")
            return self._service

        except FileNotFoundError:
            raise
        except GmailClientError:
            raise
        except Exception as e:
            raise AuthenticationError(f"Gmail authentication failed: {e}") from e

    def _load_or_refresh_token(self) -> Credentials | None:
        """Load existing token and refresh if expired."""
        if not self._token_file.exists():
            return None

        creds = Credentials.from_authorized_user_file(
            str(self._token_file), GMAIL_READONLY_SCOPE
        )

        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                self._save_token(creds)
                logger.info("Gmail token refreshed successfully")
            except Exception as e:
                logger.warning(f"Token refresh failed: {e}")
                return None

        return creds if creds and creds.valid else None

    def _run_oauth_flow(self) -> Credentials:
        """Run the OAuth2 installed application flow."""
        if not self._credentials_file.exists():
            raise FileNotFoundError(
                f"Gmail credentials file not found: {self._credentials_file}. "
                f"Create it from the Google Cloud Console OAuth2 client config."
            )

        flow = InstalledAppFlow.from_client_secrets_file(
            str(self._credentials_file), GMAIL_READONLY_SCOPE
        )
        creds = flow.run_local_server(port=0)
        self._save_token(creds)
        return creds

    def _save_token(self, creds: Credentials) -> None:
        """Save credentials token to file."""
        self._token_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self._token_file, "w") as f:
            f.write(creds.to_json())
        logger.info(f"Gmail token saved to {self._token_file}")

    def _validate_scopes(self, creds: Credentials) -> None:
        """SECURITY: Verify the token only has read-only scope.

        Raises AuthenticationError if ANY write scope is detected.
        """
        if not creds.scopes:
            return  # Scopes may not be available on all credential types

        write_scopes = {
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.compose",
            "https://mail.google.com/",
        }
        found_write = set(creds.scopes) & write_scopes
        if found_write:
            raise AuthenticationError(
                f"SECURITY VIOLATION: Token has write scopes: {found_write}. "
                f"JobFlowTrack requires gmail.readonly ONLY. Delete {self._token_file} "
                f"and re-authenticate with read-only scope."
            )

    def _ensure_connected(self) -> None:
        """Ensure the client is connected before making API calls."""
        if not self._service:
            raise GmailClientError(
                "Gmail client not connected. Call connect() first."
            )

    def fetch_new_emails(
        self,
        since_timestamp: datetime | None = None,
        max_results: int = 50,
    ) -> list[ParsedEmail]:
        """Fetch new emails since the given timestamp.

        Args:
            since_timestamp: Only fetch emails after this time. If None, fetches recent.
            max_results: Maximum number of emails to fetch (default 50).

        Returns:
            List of ParsedEmail objects, newest first.

        Raises:
            GmailClientError: If the API call fails.
            RateLimitError: If rate limited by Gmail API.
        """
        self._ensure_connected()

        try:
            query = "in:inbox"
            if since_timestamp:
                # Gmail uses epoch seconds for after: filter
                epoch = int(since_timestamp.timestamp())
                query += f" after:{epoch}"

            results = (
                self._service.users()
                .messages()
                .list(userId="me", q=query, maxResults=max_results)
                .execute()
            )

            messages = results.get("messages", [])
            if not messages:
                return []

            parsed = []
            for msg_stub in messages:
                try:
                    email = self.get_email(msg_stub["id"])
                    if email:
                        parsed.append(email)
                except Exception as e:
                    logger.warning(f"Failed to parse email {msg_stub['id']}: {e}")

            return parsed

        except HttpError as e:
            if e.resp.status == 429:
                raise RateLimitError("Gmail API rate limit exceeded. Retry later.") from e
            raise GmailClientError(f"Gmail API error: {e}") from e
        except Exception as e:
            raise GmailClientError(f"Failed to fetch emails: {e}") from e

    def get_email(self, message_id: str) -> ParsedEmail | None:
        """Fetch and parse a single email by message ID.

        Args:
            message_id: Gmail message ID.

        Returns:
            ParsedEmail or None if parsing fails.
        """
        self._ensure_connected()

        try:
            msg = (
                self._service.users()
                .messages()
                .get(userId="me", id=message_id, format="full")
                .execute()
            )
            return self._parse_message(msg)

        except HttpError as e:
            if e.resp.status == 429:
                raise RateLimitError("Gmail API rate limit exceeded.") from e
            if e.resp.status == 404:
                logger.warning(f"Email {message_id} not found")
                return None
            raise GmailClientError(f"Failed to get email {message_id}: {e}") from e

    def get_thread(self, thread_id: str) -> list[ParsedEmail]:
        """Fetch all emails in a thread.

        Args:
            thread_id: Gmail thread ID.

        Returns:
            List of ParsedEmail objects in the thread.
        """
        self._ensure_connected()

        try:
            thread = (
                self._service.users()
                .threads()
                .get(userId="me", id=thread_id, format="full")
                .execute()
            )

            parsed = []
            for msg in thread.get("messages", []):
                email = self._parse_message(msg)
                if email:
                    parsed.append(email)
            return parsed

        except HttpError as e:
            if e.resp.status == 429:
                raise RateLimitError("Gmail API rate limit exceeded.") from e
            raise GmailClientError(f"Failed to get thread {thread_id}: {e}") from e

    def _parse_message(self, msg: dict) -> ParsedEmail | None:
        """Parse a raw Gmail API message into a ParsedEmail."""
        try:
            headers = {
                h["name"].lower(): h["value"]
                for h in msg.get("payload", {}).get("headers", [])
            }

            from_raw = headers.get("from", "")
            from_name, from_address = parseaddr(from_raw)
            if not from_address:
                from_address = from_raw

            subject = headers.get("subject", "(no subject)")
            date_str = headers.get("date", "")
            received_at = self._parse_date(date_str)

            body = self._extract_body(msg.get("payload", {}))
            preview = body[:500] if body else ""

            return ParsedEmail(
                message_id=msg["id"],
                thread_id=msg.get("threadId", ""),
                from_address=from_address,
                from_name=from_name or "",
                subject=subject,
                body_preview=preview,
                body_full=body,
                received_at=received_at,
                snippet=msg.get("snippet", ""),
                labels=msg.get("labelIds", []),
            )
        except Exception as e:
            logger.warning(f"Failed to parse message: {e}")
            return None

    def _extract_body(self, payload: dict) -> str:
        """Extract the text body from a Gmail message payload.

        Handles multipart messages, preferring text/plain over text/html.
        """
        # Direct body (simple messages)
        body_data = payload.get("body", {}).get("data")
        mime_type = payload.get("mimeType", "")

        if body_data and mime_type == "text/plain":
            return self._decode_body(body_data)

        # Multipart messages — look through parts
        parts = payload.get("parts", [])
        plain_text = ""
        html_text = ""

        for part in parts:
            part_mime = part.get("mimeType", "")
            part_data = part.get("body", {}).get("data")

            if part_mime == "text/plain" and part_data:
                plain_text = self._decode_body(part_data)
            elif part_mime == "text/html" and part_data:
                html_text = self._decode_body(part_data)
            elif part_mime.startswith("multipart/"):
                # Recurse into nested multipart
                nested = self._extract_body(part)
                if nested:
                    plain_text = plain_text or nested

        # Prefer plain text; fall back to stripped HTML
        if plain_text:
            return plain_text
        if html_text:
            return self._strip_html(html_text)

        # Last resort: direct body of any type
        if body_data:
            return self._decode_body(body_data)

        return ""

    @staticmethod
    def _decode_body(data: str) -> str:
        """Decode base64url-encoded email body."""
        try:
            decoded = base64.urlsafe_b64decode(data)
            return decoded.decode("utf-8", errors="replace")
        except Exception:
            return ""

    @staticmethod
    def _strip_html(html: str) -> str:
        """Strip HTML tags to get plain text (simple approach)."""
        text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"&lt;", "<", text)
        text = re.sub(r"&gt;", ">", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def _parse_date(date_str: str) -> datetime:
        """Parse an email Date header into a datetime."""
        if not date_str:
            return datetime.now(timezone.utc)

        from email.utils import parsedate_to_datetime

        try:
            return parsedate_to_datetime(date_str)
        except Exception:
            return datetime.now(timezone.utc)
