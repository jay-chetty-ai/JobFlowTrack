"""Drafts review page — list, edit, approve, and discard draft replies."""

import streamlit as st
import httpx

API_BASE = "http://localhost:8000/api/v1"

st.set_page_config(page_title="Drafts - JobFlowTrack", page_icon="✏️", layout="wide")
st.title("✏️ Draft Responses")

DRAFT_STATUSES = ["pending", "approved", "discarded"]

# ── Sidebar Filters ──────────────────────────────────────────────────────

st.sidebar.header("Filters")
filter_status = st.sidebar.selectbox("Status", ["All"] + DRAFT_STATUSES)

# ── Fetch Drafts ─────────────────────────────────────────────────────────

params: dict = {"per_page": 50}
if filter_status != "All":
    params["status"] = filter_status

try:
    resp = httpx.get(f"{API_BASE}/drafts/", params=params, timeout=10)
    if resp.status_code == 200:
        data = resp.json()
        drafts = data["drafts"]
        total = data["total"]

        st.caption(f"Showing {len(drafts)} of {total} drafts")

        if not drafts:
            st.info("No drafts found. Drafts are generated when recruiter emails arrive.")
        else:
            for draft in drafts:
                draft_id = draft["id"]
                status = draft["status"]
                status_icon = {"pending": "⏳", "approved": "✅", "discarded": "🗑️"}.get(status, "❓")

                with st.expander(
                    f"{status_icon} Draft #{draft_id}  |  Status: `{status}`  |  "
                    f"Created: {draft['created_at'][:10]}"
                ):
                    # Show email context if available
                    if draft.get("email_id"):
                        try:
                            email_resp = httpx.get(
                                f"{API_BASE}/emails/{draft['email_id']}", timeout=10
                            )
                            if email_resp.status_code == 200:
                                email = email_resp.json()
                                st.write(f"📧 **From:** {email.get('from_name', '')} <{email['from_address']}>")
                                st.write(f"**Subject:** {email.get('subject', 'N/A')}")
                                if email.get("body_preview"):
                                    st.write(f"**Preview:** {email['body_preview'][:200]}...")
                        except httpx.ConnectError:
                            pass

                    # Show job context if available
                    if draft.get("job_id"):
                        try:
                            job_resp = httpx.get(
                                f"{API_BASE}/jobs/{draft['job_id']}", timeout=10
                            )
                            if job_resp.status_code == 200:
                                job = job_resp.json()
                                st.write(f"💼 **Job:** {job['company']} — {job['position']} (`{job['status']}`)")
                        except httpx.ConnectError:
                            pass

                    st.divider()

                    # Editable draft text
                    edited_text = st.text_area(
                        "Draft Text",
                        value=draft["draft_text"],
                        height=200,
                        key=f"text_{draft_id}",
                    )

                    # Action buttons
                    col1, col2, col3, col4 = st.columns(4)

                    if status == "pending":
                        with col1:
                            if st.button("✅ Approve", key=f"approve_{draft_id}"):
                                try:
                                    # Save any text edits first
                                    if edited_text != draft["draft_text"]:
                                        httpx.put(
                                            f"{API_BASE}/drafts/{draft_id}",
                                            json={"draft_text": edited_text},
                                            timeout=10,
                                        )
                                    r = httpx.post(
                                        f"{API_BASE}/drafts/{draft_id}/approve", timeout=10
                                    )
                                    if r.status_code == 200:
                                        st.success("Draft approved!")
                                        st.rerun()
                                    else:
                                        st.error(f"Error: {r.json()}")
                                except httpx.ConnectError:
                                    st.error("Cannot connect to API.")

                        with col2:
                            if st.button("🗑️ Discard", key=f"discard_{draft_id}"):
                                try:
                                    r = httpx.post(
                                        f"{API_BASE}/drafts/{draft_id}/discard", timeout=10
                                    )
                                    if r.status_code == 200:
                                        st.success("Draft discarded.")
                                        st.rerun()
                                    else:
                                        st.error(f"Error: {r.json()}")
                                except httpx.ConnectError:
                                    st.error("Cannot connect to API.")

                        with col3:
                            if st.button("💾 Save Edits", key=f"save_{draft_id}"):
                                try:
                                    r = httpx.put(
                                        f"{API_BASE}/drafts/{draft_id}",
                                        json={"draft_text": edited_text},
                                        timeout=10,
                                    )
                                    if r.status_code == 200:
                                        st.success("Saved!")
                                        st.rerun()
                                    else:
                                        st.error(f"Error: {r.json()}")
                                except httpx.ConnectError:
                                    st.error("Cannot connect to API.")

                    with col4:
                        if st.button("🗑️ Delete", key=f"del_{draft_id}"):
                            try:
                                r = httpx.delete(f"{API_BASE}/drafts/{draft_id}", timeout=10)
                                if r.status_code == 204:
                                    st.success("Deleted!")
                                    st.rerun()
                                else:
                                    st.error(f"Error: {r.text}")
                            except httpx.ConnectError:
                                st.error("Cannot connect to API.")

                    if draft.get("reviewed_at"):
                        st.caption(f"Reviewed: {draft['reviewed_at'][:19]}")
    else:
        st.error(f"API error: {resp.status_code}")
except httpx.ConnectError:
    st.error("❌ Cannot connect to the JobFlowTrack API. Make sure the backend is running on port 8000.")
except Exception as e:
    st.error(f"Error: {e}")
