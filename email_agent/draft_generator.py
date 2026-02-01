"""LLM-powered draft response generator for recruiter emails.

Generates context-aware draft replies using the provider abstraction layer.
Drafts are stored with status "pending" — NEVER auto-sent.

Templates:
- Recruiter reply: Professional acknowledgment, express interest
- Interview scheduling: Confirm availability, ask for details
- Follow-up: Polite check-in on application status
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from providers.base import LLMProvider

logger = logging.getLogger(__name__)


class DraftType(str, Enum):
    """Types of draft responses."""
    RECRUITER_REPLY = "recruiter_reply"
    INTERVIEW_SCHEDULING = "interview_scheduling"
    FOLLOW_UP = "follow_up"
    GENERAL = "general"


@dataclass
class DraftContext:
    """Context for generating a draft response."""
    email_from: str = ""
    email_subject: str = ""
    email_body: str = ""
    email_type: str = ""
    company: str = ""
    position: str = ""
    jd_summary: str = ""
    prior_emails: list[str] | None = None
    candidate_name: str = "Jay"


@dataclass
class GeneratedDraft:
    """Result of draft generation."""
    draft_text: str
    draft_type: DraftType
    success: bool = True
    error: str | None = None


# ── Template-based fallback (no LLM) ────────────────────────────────────

TEMPLATES = {
    DraftType.RECRUITER_REPLY: """Hi {recruiter_name},

Thank you for reaching out regarding the {position} position{company_clause}. I'm very interested in this opportunity and would love to learn more about the role and team.

I'd be happy to discuss my background and how it aligns with what you're looking for. Please let me know a convenient time to connect.

Best regards,
{candidate_name}""",

    DraftType.INTERVIEW_SCHEDULING: """Hi {recruiter_name},

Thank you for the interview invitation for the {position} role{company_clause}. I'm excited about the opportunity to learn more.

I'm available at the following times:
- [Please add your availability]

Please let me know which time works best, and I'll confirm right away.

Best regards,
{candidate_name}""",

    DraftType.FOLLOW_UP: """Hi {recruiter_name},

I hope this message finds you well. I wanted to follow up on my application for the {position} position{company_clause}.

I remain very interested in this opportunity and would welcome the chance to discuss how my experience aligns with your team's needs. Please don't hesitate to reach out if you need any additional information from me.

Thank you for your time and consideration.

Best regards,
{candidate_name}""",

    DraftType.GENERAL: """Hi {recruiter_name},

Thank you for your message regarding the {position} position{company_clause}. I appreciate you reaching out.

I'd be happy to discuss this further. Please let me know how you'd like to proceed.

Best regards,
{candidate_name}""",
}


def _extract_recruiter_name(from_address: str, from_name: str = "") -> str:
    """Extract a greeting-friendly name from email sender info."""
    if from_name:
        # Use first name
        parts = from_name.strip().split()
        if parts:
            return parts[0]
    # Fall back to email local part
    local = from_address.split("@")[0] if "@" in from_address else from_address
    return local.replace(".", " ").replace("_", " ").title()


def _determine_draft_type(email_type: str) -> DraftType:
    """Map email classification to draft type."""
    mapping = {
        "recruiter_reply": DraftType.RECRUITER_REPLY,
        "interview_invite": DraftType.INTERVIEW_SCHEDULING,
        "follow_up": DraftType.FOLLOW_UP,
    }
    return mapping.get(email_type, DraftType.GENERAL)


def generate_draft_from_template(context: DraftContext) -> GeneratedDraft:
    """Generate a draft using templates (no LLM needed).

    This is the fallback when no LLM provider is available.
    """
    draft_type = _determine_draft_type(context.email_type)
    template = TEMPLATES[draft_type]

    recruiter_name = _extract_recruiter_name(context.email_from)
    company_clause = f" at {context.company}" if context.company else ""

    draft_text = template.format(
        recruiter_name=recruiter_name,
        position=context.position or "the open",
        company_clause=company_clause,
        candidate_name=context.candidate_name,
    )

    return GeneratedDraft(
        draft_text=draft_text,
        draft_type=draft_type,
        success=True,
    )


async def generate_draft_with_llm(
    provider: LLMProvider,
    context: DraftContext,
) -> GeneratedDraft:
    """Generate a context-aware draft reply using the LLM provider.

    Falls back to template if LLM fails.
    """
    draft_type = _determine_draft_type(context.email_type)

    # Build context for the LLM
    prior_context = ""
    if context.prior_emails:
        prior_context = "\n\nPrior emails in thread:\n" + "\n---\n".join(
            context.prior_emails[-3:]  # Last 3 emails for context
        )

    jd_context = ""
    if context.jd_summary:
        jd_context = f"\n\nJob description summary:\n{context.jd_summary[:500]}"

    prompt = f"""Generate a professional email reply for a job application context.

Draft type: {draft_type.value}
Candidate name: {context.candidate_name}

Original email:
From: {context.email_from}
Subject: {context.email_subject}
Body: {context.email_body[:1000]}

Job details:
Company: {context.company or 'Unknown'}
Position: {context.position or 'Unknown'}
{jd_context}
{prior_context}

Guidelines:
- Be professional, concise, and warm
- Express genuine interest
- For interview scheduling, ask about availability
- For recruiter replies, acknowledge their message and show enthusiasm
- For follow-ups, be polite but not pushy
- Do NOT include a subject line — just the email body
- Sign off as {context.candidate_name}

Write only the email body, nothing else."""

    try:
        response = await provider.analyze(prompt=prompt, context={
            "draft_type": draft_type.value,
            "company": context.company,
            "position": context.position,
        })

        if response and response.strip():
            return GeneratedDraft(
                draft_text=response.strip(),
                draft_type=draft_type,
                success=True,
            )
    except Exception as e:
        logger.warning(f"LLM draft generation failed, falling back to template: {e}")

    # Fallback to template
    return generate_draft_from_template(context)


def generate_draft(
    context: DraftContext,
    provider: LLMProvider | None = None,
) -> GeneratedDraft:
    """Main entry point for draft generation.

    Uses LLM if provider is available, otherwise falls back to templates.

    Args:
        context: DraftContext with email and job details.
        provider: Optional LLM provider for AI-powered drafts.

    Returns:
        GeneratedDraft with the draft text and metadata.
    """
    if provider is not None:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Already in async context — fall through to template
                pass
            else:
                return loop.run_until_complete(
                    generate_draft_with_llm(provider, context)
                )
        except RuntimeError:
            return asyncio.run(
                generate_draft_with_llm(provider, context)
            )

    return generate_draft_from_template(context)
