"""Link incoming emails to existing job applications.

Matching strategies (in priority order):
1. Thread match — if prior emails in the same thread are linked to a job
2. Sender domain match — sender's email domain → company name in jobs table
3. Subject line match — fuzzy match subject keywords against job position/company
"""

import logging
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

from db.models import Job, Email

logger = logging.getLogger(__name__)

# Minimum fuzzy match score to consider a match (0-100)
MIN_FUZZY_SCORE = 65

# Common email domains that should NOT be matched to companies
GENERIC_DOMAINS = {
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com",
    "aol.com", "icloud.com", "mail.com", "protonmail.com",
    "proton.me", "zoho.com", "yandex.com", "tutanota.com",
    "fastmail.com", "hey.com",
}


@dataclass
class MatchResult:
    """Result of job matching attempt."""

    job_id: int | None
    confidence: float  # 0.0 to 1.0
    match_method: str  # thread, domain, subject, none
    job_company: str = ""
    job_position: str = ""


def _extract_domain(email_address: str) -> str:
    """Extract the domain from an email address."""
    if "@" in email_address:
        return email_address.split("@")[-1].lower().strip()
    return ""


def _normalize_company(name: str) -> str:
    """Normalize a company name for matching.

    Strips common suffixes (Inc, LLC, Corp, Ltd) and lowercases.
    """
    name = name.lower().strip()
    # Remove common suffixes
    suffixes = [
        r"\s*,?\s*(inc\.?|incorporated)$",
        r"\s*,?\s*(llc|l\.l\.c\.)$",
        r"\s*,?\s*(corp\.?|corporation)$",
        r"\s*,?\s*(ltd\.?|limited)$",
        r"\s+co\.?$",
        r"\s*,?\s*company$",
        r"\s*,?\s*(plc|p\.l\.c\.)$",
        r"\s*,?\s*(gmbh|ag|sa|nv)$",
    ]
    for suffix in suffixes:
        name = re.sub(suffix, "", name, flags=re.IGNORECASE)
    return name.strip()


def _domain_to_company(domain: str) -> str:
    """Convert an email domain to a likely company name.

    e.g., 'recruiting.acme.com' → 'acme'
          'hr.google.com' → 'google'
          'amazon.com' → 'amazon'
    """
    parts = domain.split(".")
    # Remove TLDs (.com, .org, .co.uk, etc.)
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net"}:
        return parts[-3]
    elif len(parts) >= 2:
        return parts[-2]
    return domain


def match_by_thread(
    thread_id: str,
    db: Session,
) -> MatchResult | None:
    """Match by email thread — if prior emails in this thread are linked."""
    if not thread_id:
        return None

    prior = (
        db.query(Email)
        .filter(Email.thread_id == thread_id, Email.job_id.isnot(None))
        .first()
    )

    if prior and prior.job_id:
        job = db.query(Job).filter(Job.id == prior.job_id).first()
        if job:
            return MatchResult(
                job_id=job.id,
                confidence=0.95,
                match_method="thread",
                job_company=job.company,
                job_position=job.position,
            )

    return None


def match_by_domain(
    from_address: str,
    db: Session,
) -> MatchResult | None:
    """Match by sender domain → company name in jobs table."""
    domain = _extract_domain(from_address)
    if not domain or domain in GENERIC_DOMAINS:
        return None

    company_hint = _domain_to_company(domain)
    if not company_hint:
        return None

    # Get all jobs and fuzzy match company names against domain
    jobs = db.query(Job).all()
    if not jobs:
        return None

    best_match = None
    best_score = 0.0

    for job in jobs:
        norm_company = _normalize_company(job.company)
        # Check if domain company hint matches the job company
        score = fuzz.partial_ratio(company_hint, norm_company)

        # Also check if domain itself appears in the job URL
        url_bonus = 0
        if job.job_url and domain in job.job_url.lower():
            url_bonus = 20

        total_score = min(score + url_bonus, 100)

        if total_score > best_score and total_score >= MIN_FUZZY_SCORE:
            best_score = total_score
            best_match = job

    if best_match:
        return MatchResult(
            job_id=best_match.id,
            confidence=best_score / 100.0,
            match_method="domain",
            job_company=best_match.company,
            job_position=best_match.position,
        )

    return None


def match_by_subject(
    subject: str,
    from_address: str,
    db: Session,
) -> MatchResult | None:
    """Match by subject line keywords against job position/company."""
    if not subject:
        return None

    jobs = db.query(Job).all()
    if not jobs:
        return None

    subject_lower = subject.lower()
    best_match = None
    best_score = 0.0

    for job in jobs:
        # Build candidate strings to match against
        candidates = [
            job.company.lower(),
            job.position.lower(),
            f"{job.company} {job.position}".lower(),
        ]

        for candidate in candidates:
            score = fuzz.partial_ratio(candidate, subject_lower)
            if score > best_score:
                best_score = score
                best_match = job

    if best_match and best_score >= MIN_FUZZY_SCORE:
        return MatchResult(
            job_id=best_match.id,
            confidence=best_score / 100.0,
            match_method="subject",
            job_company=best_match.company,
            job_position=best_match.position,
        )

    return None


def match_email_to_job(
    from_address: str,
    subject: str,
    thread_id: str,
    db: Session,
) -> MatchResult:
    """Try all matching strategies and return the best match.

    Priority order:
    1. Thread match (highest confidence — prior emails linked)
    2. Domain match (sender domain → company)
    3. Subject match (fuzzy subject → position/company)

    Args:
        from_address: Sender email address.
        subject: Email subject line.
        thread_id: Gmail thread ID.
        db: Database session.

    Returns:
        MatchResult with job_id (or None if no match).
    """
    # 1. Thread match
    result = match_by_thread(thread_id, db)
    if result:
        logger.info(
            f"Matched email to job {result.job_id} via thread "
            f"({result.job_company} - {result.job_position})"
        )
        return result

    # 2. Domain match
    result = match_by_domain(from_address, db)
    if result:
        logger.info(
            f"Matched email to job {result.job_id} via domain "
            f"({result.job_company} - {result.job_position})"
        )
        return result

    # 3. Subject match
    result = match_by_subject(subject, from_address, db)
    if result:
        logger.info(
            f"Matched email to job {result.job_id} via subject "
            f"({result.job_company} - {result.job_position})"
        )
        return result

    # No match
    return MatchResult(
        job_id=None,
        confidence=0.0,
        match_method="none",
    )
