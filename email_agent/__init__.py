"""Email monitoring agent (Phase 3).

Components:
- gmail_client: Gmail API wrapper (READ-ONLY)
- classifier: Email classification (LLM + heuristics)
- job_matcher: Link emails to job applications
- notifier: WhatsApp notifications via Clawdbot
- monitor: Main monitoring orchestrator
"""

from email_agent.classifier import EmailCategory, ClassificationResult, classify_email
from email_agent.gmail_client import GmailClient, ParsedEmail
from email_agent.job_matcher import match_email_to_job, MatchResult
from email_agent.notifier import send_notification
from email_agent.monitor import EmailMonitor

__all__ = [
    "EmailCategory",
    "ClassificationResult",
    "classify_email",
    "GmailClient",
    "ParsedEmail",
    "match_email_to_job",
    "MatchResult",
    "send_notification",
    "EmailMonitor",
]
