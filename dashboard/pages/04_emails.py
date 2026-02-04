"""Email inbox page — view and manage monitored emails."""

import streamlit as st
import requests

st.set_page_config(page_title="Emails - JobFlowTrack", page_icon="📧", layout="wide")
st.title("📧 Email Monitor")

API_URL = "http://localhost:8000/api/v1"


def fetch_emails(params: dict) -> dict | None:
    """Fetch emails from the API."""
    try:
        resp = requests.get(f"{API_URL}/emails/", params=params, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        st.error(f"Failed to load emails: {e}")
        return None


def fetch_stats() -> dict | None:
    """Fetch email stats from the API."""
    try:
        resp = requests.get(f"{API_URL}/emails/stats", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def mark_read(email_id: int) -> bool:
    """Mark an email as read via the API."""
    try:
        resp = requests.put(f"{API_URL}/emails/{email_id}/read", timeout=5)
        resp.raise_for_status()
        return True
    except Exception:
        return False


# ── Stats Overview ────────────────────────────────────────────────────────
stats = fetch_stats()
if stats:
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📬 Total", stats.get("total", 0))
    col2.metric("🔵 Unread", stats.get("unread", 0))

    type_counts = {s["email_type"]: s["count"] for s in stats.get("by_type", [])}
    col3.metric("🟢 Recruiter", type_counts.get("recruiter_reply", 0))
    col4.metric("🎯 Interviews", type_counts.get("interview_invite", 0))

    st.divider()

# ── Filters ───────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("🔍 Filters")

    type_options = [
        "All", "recruiter_reply", "interview_invite",
        "rejection", "confirmation", "newsletter", "unknown",
    ]
    selected_type = st.selectbox("Email Type", type_options)

    read_options = ["All", "Unread Only", "Read Only"]
    selected_read = st.selectbox("Read Status", read_options)

    job_id_filter = st.number_input(
        "Linked Job ID", min_value=0, value=0,
        help="0 = show all"
    )

    per_page = st.slider("Emails per page", 5, 50, 20)

# Build query params
params: dict = {"per_page": per_page}
if selected_type != "All":
    params["email_type"] = selected_type
if selected_read == "Unread Only":
    params["is_read"] = False
elif selected_read == "Read Only":
    params["is_read"] = True
if job_id_filter > 0:
    params["job_id"] = job_id_filter

# ── Pagination ────────────────────────────────────────────────────────────
if "email_page" not in st.session_state:
    st.session_state.email_page = 1

params["page"] = st.session_state.email_page

# ── Email List ────────────────────────────────────────────────────────────
data = fetch_emails(params)

if data and data.get("emails"):
    emails = data["emails"]
    total = data.get("total", 0)
    page = data.get("page", 1)

    st.caption(f"Showing {len(emails)} of {total} emails (page {page})")

    # Type badge colors
    TYPE_COLORS = {
        "recruiter_reply": "🟢",
        "interview_invite": "🔵",
        "rejection": "🔴",
        "confirmation": "⚪",
        "newsletter": "📰",
        "unknown": "🟡",
    }

    for email in emails:
        email_type = email.get("email_type", "unknown")
        icon = TYPE_COLORS.get(email_type, "🟡")
        read_icon = "📖" if email.get("is_read") else "📬"
        subject = email.get("subject", "(no subject)")
        sender = email.get("from_name") or email.get("from_address", "Unknown")
        preview = email.get("body_preview", "")[:100]
        job_link = f" 🔗 Job #{email['job_id']}" if email.get("job_id") else ""

        with st.expander(
            f"{read_icon} {icon} **{subject}** — {sender}{job_link}",
            expanded=False,
        ):
            col1, col2 = st.columns([3, 1])
            with col1:
                st.write(f"**From:** {sender} ({email.get('from_address', '')})")
                st.write(f"**Subject:** {subject}")
                st.write(f"**Type:** {icon} {email_type}")
                if email.get("job_id"):
                    st.write(f"**Linked Job:** #{email['job_id']}")
            with col2:
                received = email.get("received_at", "")
                st.write(f"**Received:** {received}")
                st.write(f"**Read:** {'Yes' if email.get('is_read') else 'No'}")

            st.divider()

            # Show full body
            body = None
            try:
                detail_resp = requests.get(
                    f"{API_URL}/emails/{email['id']}", timeout=5
                )
                if detail_resp.ok:
                    body = detail_resp.json().get("body_full", "")
            except Exception:
                pass

            if body:
                st.text_area(
                    "Email Body",
                    value=body,
                    height=250,
                    disabled=True,
                    key=f"body_{email['id']}",
                )

            # Mark as read
            if not email.get("is_read"):
                if st.button(
                    "✅ Mark as Read",
                    key=f"mark_read_{email['id']}",
                ):
                    if mark_read(email["id"]):
                        st.success("Marked as read!")
                        st.rerun()

    # Pagination controls
    st.divider()
    total_pages = max(1, (total + per_page - 1) // per_page)
    col_prev, col_info, col_next = st.columns([1, 2, 1])

    with col_prev:
        if st.button("← Previous", disabled=(page <= 1)):
            st.session_state.email_page = max(1, page - 1)
            st.rerun()

    with col_info:
        st.write(f"Page {page} of {total_pages}")

    with col_next:
        if st.button("Next →", disabled=(page >= total_pages)):
            st.session_state.email_page = page + 1
            st.rerun()

elif data:
    st.info("📭 No emails found matching your filters. The email monitor will populate this as new emails arrive.")
else:
    st.warning(
        "⚠️ Could not connect to the API. Make sure the FastAPI backend is running on port 8000."
    )
