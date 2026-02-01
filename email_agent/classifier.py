"""Email classification — categorize incoming emails.

Uses a two-stage pipeline:
1. Rule-based pre-filter (skip newsletters, noreply, automated)
2. LLM classification if available, fallback to keyword heuristics

Categories: recruiter_reply, interview_invite, rejection, confirmation, newsletter, unknown
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from enum import Enum

from providers.base import LLMProvider

logger = logging.getLogger(__name__)


class EmailCategory(str, Enum):
    """Email classification categories."""

    RECRUITER_REPLY = "recruiter_reply"
    INTERVIEW_INVITE = "interview_invite"
    REJECTION = "rejection"
    CONFIRMATION = "confirmation"
    NEWSLETTER = "newsletter"
    UNKNOWN = "unknown"


@dataclass
class ClassificationResult:
    """Result of email classification."""

    category: EmailCategory
    confidence: float  # 0.0 to 1.0
    reason: str = ""


# ── Pre-filter rules ─────────────────────────────────────────────────────

SKIP_SENDERS = [
    "noreply@",
    "no-reply@",
    "donotreply@",
    "notifications@",
    "mailer-daemon@",
    "postmaster@",
    "news@",
    "newsletter@",
    "updates@",
    "digest@",
    "info@linkedin.com",
    "messages-noreply@linkedin.com",
]

NEWSLETTER_SUBJECTS = [
    "daily digest",
    "weekly roundup",
    "newsletter",
    "unsubscribe",
    "weekly jobs",
    "top picks for you",
    "new jobs for you",
]

# ── Keyword heuristics ───────────────────────────────────────────────────

INTERVIEW_KEYWORDS = [
    "interview", "schedule", "calendar invite", "zoom link", "teams link",
    "meet with", "phone screen", "technical screen", "panel interview",
    "on-site", "onsite", "virtual interview", "interview slot",
    "availability", "available to meet", "available for a call",
    "set up a time", "book a time", "schedule a call",
]

REJECTION_KEYWORDS = [
    "unfortunately", "regret to inform", "not moving forward",
    "decided not to proceed", "position has been filled",
    "other candidates", "not selected", "declined",
    "will not be moving", "unable to offer",
    "we have decided to go with", "not a match",
    "after careful consideration",
]

RECRUITER_KEYWORDS = [
    "regarding your application", "following up",
    "your resume", "your profile", "your background",
    "interested in your", "great fit", "opportunity",
    "role at", "position at", "team at",
    "next steps", "move forward", "proceed",
    "hiring manager", "recruiter",
]

CONFIRMATION_KEYWORDS = [
    "application received", "successfully submitted",
    "thank you for applying", "we received your application",
    "application confirmation", "submitted successfully",
    "your application for", "we have received",
]


def _is_skip_sender(from_address: str) -> bool:
    """Check if sender should be auto-filtered."""
    addr_lower = from_address.lower()
    return any(skip in addr_lower for skip in SKIP_SENDERS)


def _is_newsletter_subject(subject: str) -> bool:
    """Check if subject matches newsletter patterns."""
    subj_lower = subject.lower()
    return any(kw in subj_lower for kw in NEWSLETTER_SUBJECTS)


def _keyword_score(text: str, keywords: list[str]) -> float:
    """Calculate a normalized match score for keyword list against text."""
    if not text:
        return 0.0
    text_lower = text.lower()
    hits = sum(1 for kw in keywords if kw in text_lower)
    return min(hits / max(len(keywords) * 0.3, 1), 1.0)


def classify_with_heuristics(
    from_address: str,
    subject: str,
    body: str,
) -> ClassificationResult:
    """Classify email using keyword heuristics (no LLM).

    This is the fallback classifier when no LLM provider is available.
    """
    combined = f"{subject} {body}"

    # Check confirmation first (usually automated)
    conf_score = _keyword_score(combined, CONFIRMATION_KEYWORDS)
    if conf_score > 0.3:
        return ClassificationResult(
            category=EmailCategory.CONFIRMATION,
            confidence=min(conf_score + 0.2, 0.95),
            reason="Keyword match: application confirmation",
        )

    # Check rejection
    rej_score = _keyword_score(combined, REJECTION_KEYWORDS)
    if rej_score > 0.25:
        return ClassificationResult(
            category=EmailCategory.REJECTION,
            confidence=min(rej_score + 0.2, 0.95),
            reason="Keyword match: rejection indicators",
        )

    # Check interview invite
    int_score = _keyword_score(combined, INTERVIEW_KEYWORDS)
    if int_score > 0.2:
        return ClassificationResult(
            category=EmailCategory.INTERVIEW_INVITE,
            confidence=min(int_score + 0.15, 0.95),
            reason="Keyword match: interview/scheduling language",
        )

    # Check recruiter reply
    rec_score = _keyword_score(combined, RECRUITER_KEYWORDS)
    if rec_score > 0.15:
        return ClassificationResult(
            category=EmailCategory.RECRUITER_REPLY,
            confidence=min(rec_score + 0.1, 0.90),
            reason="Keyword match: recruiter language",
        )

    return ClassificationResult(
        category=EmailCategory.UNKNOWN,
        confidence=0.3,
        reason="No strong keyword matches",
    )


async def classify_with_llm(
    provider: LLMProvider,
    from_address: str,
    subject: str,
    body: str,
) -> ClassificationResult:
    """Classify email using LLM provider.

    Falls back to heuristics if LLM call fails.
    """
    prompt = f"""Classify this email into exactly one of these categories:
- recruiter_reply: A recruiter or hiring person responding about a job application
- interview_invite: An invitation to interview (phone screen, video, onsite)
- rejection: A rejection or "we've moved on" message
- confirmation: An automated "we received your application" confirmation
- newsletter: A newsletter, job alert, or marketing email
- unknown: Cannot confidently classify

Email:
From: {from_address}
Subject: {subject}
Body (first 1000 chars): {body[:1000]}

Respond with ONLY a JSON object:
{{"category": "<category>", "confidence": <0.0-1.0>, "reason": "<brief reason>"}}"""

    try:
        response = await provider.classify(
            text=prompt,
            categories=[c.value for c in EmailCategory],
        )

        # Try to parse the LLM response
        import json

        # Extract JSON from response (may have markdown wrapping)
        json_match = re.search(r"\{[^}]+\}", response)
        if json_match:
            data = json.loads(json_match.group())
            category = data.get("category", "unknown")
            confidence = float(data.get("confidence", 0.5))
            reason = data.get("reason", "LLM classification")

            try:
                cat = EmailCategory(category)
            except ValueError:
                cat = EmailCategory.UNKNOWN

            return ClassificationResult(
                category=cat,
                confidence=max(0.0, min(1.0, confidence)),
                reason=reason,
            )

    except Exception as e:
        logger.warning(f"LLM classification failed, falling back to heuristics: {e}")

    return classify_with_heuristics(from_address, subject, body)


def classify_email(
    from_address: str,
    subject: str,
    body: str,
    provider: LLMProvider | None = None,
) -> ClassificationResult:
    """Main classification entry point.

    Pipeline:
    1. Pre-filter: skip known newsletter/noreply senders
    2. If LLM provider available: use LLM classification
    3. Fallback: keyword heuristic classification

    Args:
        from_address: Sender email address.
        subject: Email subject line.
        body: Email body text.
        provider: Optional LLM provider for AI classification.

    Returns:
        ClassificationResult with category, confidence, and reason.
    """
    # Stage 1: Pre-filter
    if _is_skip_sender(from_address):
        return ClassificationResult(
            category=EmailCategory.NEWSLETTER,
            confidence=0.95,
            reason=f"Auto-filtered: skip sender pattern ({from_address})",
        )

    if _is_newsletter_subject(subject):
        return ClassificationResult(
            category=EmailCategory.NEWSLETTER,
            confidence=0.85,
            reason=f"Auto-filtered: newsletter subject pattern",
        )

    # Stage 2: LLM classification (if available)
    if provider is not None:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Already in async context — can't use run_until_complete
                # Fall through to heuristics
                pass
            else:
                return loop.run_until_complete(
                    classify_with_llm(provider, from_address, subject, body)
                )
        except RuntimeError:
            # No event loop — create one
            return asyncio.run(
                classify_with_llm(provider, from_address, subject, body)
            )

    # Stage 3: Keyword heuristics
    return classify_with_heuristics(from_address, subject, body)
