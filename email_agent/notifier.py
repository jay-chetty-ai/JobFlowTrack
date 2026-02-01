"""WhatsApp notifications via Clawdbot webhook.

Formats and sends notifications for different email types.
Gracefully degrades if webhook is not configured.
"""

import logging
from datetime import datetime

import httpx

from config.settings import get_settings
from email_agent.classifier import EmailCategory

logger = logging.getLogger(__name__)

# Notification templates per email type
TEMPLATES = {
    EmailCategory.RECRUITER_REPLY: """📧 *New Recruiter Response*

🏢 Company: {company}
💼 Position: {position}
👤 From: {from_name} ({from_address})
📅 Received: {received_at}

📝 Preview:
"{preview}"

🔗 Check dashboard for full email.""",

    EmailCategory.INTERVIEW_INVITE: """🎯 *Interview Invitation!*

🏢 Company: {company}
💼 Position: {position}
👤 From: {from_name} ({from_address})
📅 Received: {received_at}

📝 Details:
"{preview}"

⚡ Action needed — check dashboard for details!""",

    EmailCategory.REJECTION: """📭 *Application Update*

🏢 Company: {company}
💼 Position: {position}
👤 From: {from_name} ({from_address})
📅 Received: {received_at}

📝 Summary:
"{preview}"

Keep going! 💪""",

    EmailCategory.UNKNOWN: """📧 *New Job-Related Email*

👤 From: {from_name} ({from_address})
📄 Subject: {subject}
📅 Received: {received_at}

📝 Preview:
"{preview}"

🔗 Check dashboard to classify and review.""",
}


def _format_notification(
    category: EmailCategory,
    from_name: str,
    from_address: str,
    subject: str,
    body_preview: str,
    received_at: datetime | str,
    company: str = "Unknown",
    position: str = "Unknown",
) -> str:
    """Format a notification message based on email category."""
    template = TEMPLATES.get(category, TEMPLATES[EmailCategory.UNKNOWN])

    preview = body_preview[:200] + "..." if len(body_preview) > 200 else body_preview

    if isinstance(received_at, datetime):
        received_str = received_at.strftime("%Y-%m-%d %H:%M")
    else:
        received_str = str(received_at)

    return template.format(
        company=company,
        position=position,
        from_name=from_name or "Unknown",
        from_address=from_address,
        subject=subject or "(no subject)",
        preview=preview or "(empty)",
        received_at=received_str,
    )


def should_notify(category: EmailCategory) -> bool:
    """Determine if this email category warrants a notification.

    Notifications are sent for:
    - recruiter_reply (HIGH priority)
    - interview_invite (HIGH priority)
    - rejection (LOW priority — still notify)
    - unknown (MEDIUM priority — might be important)

    NOT sent for:
    - confirmation (just log it)
    - newsletter (ignore)
    """
    return category in {
        EmailCategory.RECRUITER_REPLY,
        EmailCategory.INTERVIEW_INVITE,
        EmailCategory.REJECTION,
        EmailCategory.UNKNOWN,
    }


def send_notification(
    category: EmailCategory,
    from_name: str,
    from_address: str,
    subject: str,
    body_preview: str,
    received_at: datetime | str,
    company: str = "Unknown",
    position: str = "Unknown",
    webhook_url: str | None = None,
) -> bool:
    """Send a WhatsApp notification via Clawdbot webhook.

    Args:
        category: Email classification category.
        from_name: Sender name.
        from_address: Sender email.
        subject: Email subject.
        body_preview: First N chars of body.
        received_at: When the email was received.
        company: Matched company name (if linked to job).
        position: Matched position (if linked to job).
        webhook_url: Override webhook URL (uses settings if None).

    Returns:
        True if notification was sent successfully, False otherwise.
    """
    if not should_notify(category):
        logger.debug(f"Skipping notification for category: {category}")
        return False

    # Get webhook URL
    url = webhook_url
    if not url:
        try:
            settings = get_settings()
            url = settings.clawdbot_webhook_url
        except Exception:
            pass

    if not url:
        logger.debug("No webhook URL configured — skipping notification")
        return False

    message = _format_notification(
        category=category,
        from_name=from_name,
        from_address=from_address,
        subject=subject,
        body_preview=body_preview,
        received_at=received_at,
        company=company,
        position=position,
    )

    try:
        response = httpx.post(
            url,
            json={"message": message},
            timeout=10.0,
        )
        response.raise_for_status()
        logger.info(f"Notification sent for {category.value} email from {from_address}")
        return True

    except httpx.TimeoutException:
        logger.warning(f"Webhook timeout sending notification to {url}")
        return False
    except httpx.HTTPStatusError as e:
        logger.warning(f"Webhook HTTP error {e.response.status_code}: {e}")
        return False
    except Exception as e:
        logger.warning(f"Failed to send notification: {e}")
        return False
