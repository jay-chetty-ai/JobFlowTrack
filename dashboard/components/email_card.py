"""Email preview card component.

Renders an email preview with:
- Sender, subject, preview, timestamp
- Classification badge (color-coded)
- Linked job badge
- Read/unread indicator
"""

import streamlit as st
from datetime import datetime

# Classification badge colors
TYPE_COLORS = {
    "recruiter_reply": ("#2ecc71", "🟢"),
    "interview_invite": ("#3498db", "🔵"),
    "rejection": ("#e74c3c", "🔴"),
    "confirmation": ("#95a5a6", "⚪"),
    "newsletter": ("#bdc3c7", "📰"),
    "unknown": ("#f39c12", "🟡"),
}

TYPE_LABELS = {
    "recruiter_reply": "Recruiter Reply",
    "interview_invite": "Interview Invite",
    "rejection": "Rejection",
    "confirmation": "Confirmation",
    "newsletter": "Newsletter",
    "unknown": "Unknown",
}


def _format_time(dt: datetime | str) -> str:
    """Format datetime for display."""
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except (ValueError, TypeError):
            return str(dt)
    return dt.strftime("%b %d, %Y %H:%M")


def render_email_card(email: dict, show_body: bool = False) -> bool:
    """Render an email preview card.

    Args:
        email: Email data dict (from API response).
        show_body: Whether to show the full body (expanded view).

    Returns:
        True if the user clicked "Mark as Read" button.
    """
    email_type = email.get("email_type", "unknown")
    color, icon = TYPE_COLORS.get(email_type, ("#f39c12", "🟡"))
    label = TYPE_LABELS.get(email_type, "Unknown")
    is_read = email.get("is_read", False)

    # Read/unread styling
    read_indicator = "📖" if is_read else "📬"
    font_weight = "normal" if is_read else "bold"

    # Card container
    with st.container():
        # Header row: indicator + sender + time
        col1, col2, col3 = st.columns([0.5, 8, 3])

        with col1:
            st.write(read_indicator)

        with col2:
            sender = email.get("from_name") or email.get("from_address", "Unknown")
            st.markdown(
                f"<span style='font-weight:{font_weight};'>{sender}</span>",
                unsafe_allow_html=True,
            )

        with col3:
            received = email.get("received_at", "")
            st.caption(_format_time(received))

        # Subject + badges
        subject = email.get("subject", "(no subject)")
        badge_html = (
            f'<span style="background:{color}; color:white; padding:2px 8px; '
            f'border-radius:10px; font-size:12px;">{icon} {label}</span>'
        )

        # Job badge
        job_id = email.get("job_id")
        job_badge = ""
        if job_id:
            job_badge = (
                f' <span style="background:#8e44ad; color:white; padding:2px 8px; '
                f'border-radius:10px; font-size:12px;">🔗 Job #{job_id}</span>'
            )

        st.markdown(
            f"**{subject}** {badge_html}{job_badge}",
            unsafe_allow_html=True,
        )

        # Preview
        preview = email.get("body_preview", "")
        if preview:
            st.caption(preview[:150] + ("..." if len(preview) > 150 else ""))

        # Full body (expandable)
        if show_body:
            body = email.get("body_full", "")
            if body:
                st.text_area(
                    "Full Email",
                    value=body,
                    height=300,
                    disabled=True,
                    key=f"body_{email.get('id', 0)}",
                )

        # Mark as read button
        marked = False
        if not is_read:
            if st.button(
                "✅ Mark as Read",
                key=f"read_{email.get('id', 0)}",
                type="secondary",
            ):
                marked = True

        st.divider()
        return marked
