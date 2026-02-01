"""Applications page — add, view, edit, delete jobs."""

import streamlit as st
import httpx
from datetime import date

API_BASE = "http://localhost:8000/api/v1"

STATUSES = [
    "applied", "screening", "phone_screen", "interview",
    "technical", "final", "offer", "rejected", "withdrawn", "ghosted",
]
SOURCES = ["company_website", "linkedin", "recruiter", "referral", "indeed", "other"]
WORK_TYPES = ["remote", "hybrid", "onsite"]

st.set_page_config(page_title="Applications - JobHawk", page_icon="📋", layout="wide")
st.title("📋 Job Applications")

# --- Sidebar Filters ---
st.sidebar.header("Filters")
filter_status = st.sidebar.selectbox("Status", ["All"] + STATUSES)
filter_source = st.sidebar.selectbox("Source", ["All"] + SOURCES)
filter_company = st.sidebar.text_input("Company (search)")
sort_by = st.sidebar.selectbox("Sort by", ["date_applied", "company", "position", "status", "created_at"])
sort_order = st.sidebar.selectbox("Order", ["desc", "asc"])


# --- Add New Job ---
with st.expander("➕ Add New Application", expanded=False):
    with st.form("add_job_form"):
        col1, col2 = st.columns(2)
        with col1:
            company = st.text_input("Company *", max_chars=255)
            position = st.text_input("Position *", max_chars=255)
            source = st.selectbox("Source *", SOURCES)
            date_applied = st.date_input("Date Applied *", value=date.today())
        with col2:
            job_url = st.text_input("Job URL")
            location = st.text_input("Location")
            work_type = st.selectbox("Work Type", [""] + WORK_TYPES)
            status = st.selectbox("Status", STATUSES)

        col3, col4 = st.columns(2)
        with col3:
            salary_min = st.number_input("Salary Min", min_value=0, value=0, step=1000)
            source_detail = st.text_input("Source Detail (recruiter name, etc.)")
        with col4:
            salary_max = st.number_input("Salary Max", min_value=0, value=0, step=1000)
            resume_used = st.text_input("Resume Version Used")

        notes = st.text_area("Notes")
        jd_text = st.text_area("Job Description", height=200)
        cover_letter = st.text_area("Cover Letter")

        submitted = st.form_submit_button("Add Application")
        if submitted:
            if not company or not position:
                st.error("Company and Position are required.")
            else:
                payload = {
                    "company": company,
                    "position": position,
                    "source": source,
                    "date_applied": str(date_applied),
                    "status": status,
                }
                if job_url:
                    payload["job_url"] = job_url
                if location:
                    payload["location"] = location
                if work_type:
                    payload["work_type"] = work_type
                if salary_min > 0:
                    payload["salary_min"] = salary_min
                if salary_max > 0:
                    payload["salary_max"] = salary_max
                if source_detail:
                    payload["source_detail"] = source_detail
                if resume_used:
                    payload["resume_used"] = resume_used
                if notes:
                    payload["notes"] = notes
                if jd_text:
                    payload["jd_text"] = jd_text
                if cover_letter:
                    payload["cover_letter"] = cover_letter

                try:
                    resp = httpx.post(f"{API_BASE}/jobs/", json=payload, timeout=10)
                    if resp.status_code == 201:
                        st.success(f"✅ Added: {company} — {position}")
                        st.rerun()
                    else:
                        st.error(f"Error: {resp.json()}")
                except httpx.ConnectError:
                    st.error("❌ Cannot connect to API. Is the backend running on port 8000?")

# --- Job List ---
st.divider()
st.subheader("All Applications")

params: dict = {"sort_by": sort_by, "sort_order": sort_order, "per_page": 50}
if filter_status != "All":
    params["status"] = filter_status
if filter_source != "All":
    params["source"] = filter_source
if filter_company:
    params["company"] = filter_company

try:
    resp = httpx.get(f"{API_BASE}/jobs/", params=params, timeout=10)
    if resp.status_code == 200:
        data = resp.json()
        jobs = data["jobs"]
        total = data["total"]

        st.caption(f"Showing {len(jobs)} of {total} applications")

        if not jobs:
            st.info("No applications found. Add one above!")
        else:
            for job in jobs:
                with st.expander(f"**{job['company']}** — {job['position']}  |  Status: `{job['status']}`  |  Applied: {job['date_applied']}"):
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.write(f"**Source:** {job['source']}")
                        st.write(f"**Location:** {job.get('location') or 'N/A'}")
                        st.write(f"**Work Type:** {job.get('work_type') or 'N/A'}")
                    with col2:
                        salary_min_v = job.get("salary_min")
                        salary_max_v = job.get("salary_max")
                        if salary_min_v or salary_max_v:
                            st.write(f"**Salary:** ${salary_min_v or '?'}k — ${salary_max_v or '?'}k")
                        if job.get("job_url"):
                            st.write(f"**URL:** [{job['job_url'][:50]}...]({job['job_url']})")
                        if job.get("resume_used"):
                            st.write(f"**Resume:** {job['resume_used']}")
                    with col3:
                        # Status update
                        new_status = st.selectbox(
                            "Update Status",
                            STATUSES,
                            index=STATUSES.index(job["status"]) if job["status"] in STATUSES else 0,
                            key=f"status_{job['id']}",
                        )
                        status_notes = st.text_input("Notes", key=f"notes_{job['id']}")
                        if st.button("Update Status", key=f"btn_status_{job['id']}"):
                            try:
                                r = httpx.post(
                                    f"{API_BASE}/jobs/{job['id']}/status",
                                    json={"new_status": new_status, "notes": status_notes or None},
                                    timeout=10,
                                )
                                if r.status_code == 201:
                                    st.success("Updated!")
                                    st.rerun()
                                else:
                                    st.error(f"Error: {r.json()}")
                            except httpx.ConnectError:
                                st.error("Cannot connect to API.")

                    if job.get("notes"):
                        st.write(f"**Notes:** {job['notes']}")
                    if job.get("jd_text"):
                        with st.expander("View Job Description"):
                            st.text(job["jd_text"][:2000])

                    # Delete button
                    if st.button(f"🗑️ Delete", key=f"del_{job['id']}"):
                        try:
                            r = httpx.delete(f"{API_BASE}/jobs/{job['id']}", timeout=10)
                            if r.status_code == 204:
                                st.success("Deleted!")
                                st.rerun()
                            else:
                                st.error(f"Error: {r.text}")
                        except httpx.ConnectError:
                            st.error("Cannot connect to API.")
    else:
        st.error(f"API error: {resp.status_code}")
except httpx.ConnectError:
    st.error("❌ Cannot connect to the JobHawk API. Make sure the backend is running on port 8000.")
except Exception as e:
    st.error(f"Error: {e}")
