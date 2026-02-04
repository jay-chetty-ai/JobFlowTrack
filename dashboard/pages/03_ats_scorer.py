"""ATS Scorer page — score resumes against job descriptions."""

import streamlit as st
import httpx
import sys
import os

# Add project root to path for component imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from components.score_card import render_score_card

API_BASE = "http://localhost:8000/api/v1"

st.set_page_config(page_title="ATS Scorer - JobFlowTrack", page_icon="🎯", layout="wide")
st.title("🎯 ATS Resume Scorer")
st.caption("Score your resume against a job description to predict ATS pass-through likelihood.")


# ============================================================================
# Helper functions
# ============================================================================

def _fetch_jobs() -> list[dict]:
    """Fetch jobs from API."""
    try:
        resp = httpx.get(f"{API_BASE}/jobs/", params={"per_page": 100}, timeout=10)
        if resp.status_code == 200:
            return resp.json().get("jobs", [])
    except httpx.ConnectError:
        pass
    return []


def _fetch_resumes() -> list[dict]:
    """Fetch resumes from API."""
    try:
        resp = httpx.get(f"{API_BASE}/resumes/", timeout=10)
        if resp.status_code == 200:
            return resp.json().get("resumes", [])
    except httpx.ConnectError:
        pass
    return []


def _fetch_score_history(job_id: int) -> list[dict]:
    """Fetch scoring history for a job."""
    try:
        resp = httpx.get(f"{API_BASE}/scoring/job/{job_id}", timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except httpx.ConnectError:
        pass
    return []


# ============================================================================
# Input Section
# ============================================================================

st.subheader("📝 Input")

# --- Job Description Source ---
jd_tab_job, jd_tab_text = st.tabs(["📋 From Job Application", "✍️ Paste JD Text"])

jd_text = ""
selected_job_id = None

with jd_tab_job:
    jobs = _fetch_jobs()
    if jobs:
        jobs_with_jd = [j for j in jobs if j.get("jd_text")]
        if jobs_with_jd:
            job_options = {
                f"{j['company']} — {j['position']} ({j['status']})": j
                for j in jobs_with_jd
            }
            selected_job_label = st.selectbox(
                "Select a job application",
                options=list(job_options.keys()),
                key="job_selector",
            )
            if selected_job_label:
                selected_job = job_options[selected_job_label]
                selected_job_id = selected_job["id"]
                jd_text = selected_job.get("jd_text", "")
                with st.expander("Preview JD", expanded=False):
                    st.text(jd_text[:2000])
        else:
            st.info("No jobs with stored JD text. Add a JD to a job application, or paste one below.")
    else:
        st.warning("⚠️ Cannot load jobs. Is the API running on port 8000?")

with jd_tab_text:
    pasted_jd = st.text_area(
        "Paste the job description here",
        height=250,
        placeholder="Paste the full job description text...",
        key="jd_text_input",
    )
    if pasted_jd:
        jd_text = pasted_jd
        selected_job_id = None  # Raw text, no job association

st.divider()

# --- Resume Source ---
st.subheader("📄 Resume")
resume_tab_upload, resume_tab_saved, resume_tab_text = st.tabs(
    ["📤 Upload PDF", "💾 Saved Resume", "✍️ Paste Text"]
)

resume_text = ""
selected_resume_id = None
uploaded_file = None

with resume_tab_upload:
    uploaded_file = st.file_uploader(
        "Upload your resume (PDF)",
        type=["pdf"],
        key="resume_upload",
    )
    if uploaded_file:
        st.success(f"📄 Loaded: {uploaded_file.name}")

with resume_tab_saved:
    resumes = _fetch_resumes()
    if resumes:
        resume_options = {
            f"{r['name']} {'⭐' if r.get('is_master') else ''} (ID: {r['id']})": r
            for r in resumes
        }
        selected_resume_label = st.selectbox(
            "Select a saved resume",
            options=list(resume_options.keys()),
            key="resume_selector",
        )
        if selected_resume_label:
            selected_resume = resume_options[selected_resume_label]
            selected_resume_id = selected_resume["id"]
    else:
        st.info("No saved resumes. Upload one above or go to the Resumes page.")

with resume_tab_text:
    pasted_resume = st.text_area(
        "Paste your resume text here",
        height=250,
        placeholder="Paste your resume content...",
        key="resume_text_input",
    )
    if pasted_resume:
        resume_text = pasted_resume
        selected_resume_id = None

st.divider()

# --- Options ---
col_opt1, col_opt2 = st.columns(2)
with col_opt1:
    use_llm = st.checkbox(
        "🤖 Enable AI Deep Analysis (requires Gemini/Claude API key)",
        value=False,
        help="Uses an LLM for semantic analysis, experience/education scoring, and detailed suggestions. Requires a configured API key.",
    )
with col_opt2:
    st.caption("Without AI: keyword matching, NLP analysis, and format checks still run.")


# ============================================================================
# Score Button
# ============================================================================

st.divider()

can_score = bool(jd_text) and bool(resume_text or selected_resume_id or uploaded_file)

if st.button("🚀 Score Resume", type="primary", disabled=not can_score, use_container_width=True):
    if not jd_text:
        st.error("Please provide a job description (select a job or paste JD text).")
    elif not (resume_text or selected_resume_id or uploaded_file):
        st.error("Please provide a resume (upload, select saved, or paste text).")
    else:
        with st.spinner("⏳ Analyzing resume against job description..."):
            # Build request payload
            payload: dict = {
                "use_llm": use_llm,
            }

            # JD source
            if selected_job_id and not pasted_jd:
                payload["job_id"] = selected_job_id
            else:
                payload["jd_text"] = jd_text

            # Resume source
            if uploaded_file:
                # Upload the file first, then use its ID
                try:
                    upload_resp = httpx.post(
                        f"{API_BASE}/resumes/",
                        files={"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")},
                        data={"name": os.path.splitext(uploaded_file.name)[0]},
                        timeout=30,
                    )
                    if upload_resp.status_code == 201:
                        selected_resume_id = upload_resp.json()["id"]
                        payload["resume_id"] = selected_resume_id
                    else:
                        st.error(f"Failed to upload resume: {upload_resp.json()}")
                        st.stop()
                except httpx.ConnectError:
                    st.error("Cannot connect to API.")
                    st.stop()
            elif selected_resume_id:
                payload["resume_id"] = selected_resume_id
            else:
                payload["resume_text"] = resume_text

            # Call scoring API
            try:
                resp = httpx.post(
                    f"{API_BASE}/scoring/score",
                    json=payload,
                    timeout=60,  # LLM can be slow
                )

                if resp.status_code == 200:
                    result = resp.json()
                    st.session_state["last_score"] = result
                    st.session_state["last_score_job_id"] = selected_job_id
                    st.success("✅ Scoring complete!")
                else:
                    error_detail = resp.json().get("detail", resp.text)
                    st.error(f"Scoring failed: {error_detail}")

            except httpx.ConnectError:
                st.error("❌ Cannot connect to the API. Is the backend running?")
            except httpx.ReadTimeout:
                st.error("⏰ Request timed out. The LLM analysis might be taking too long.")
            except Exception as e:
                st.error(f"Error: {e}")

elif not can_score:
    st.caption("Provide both a job description and a resume to enable scoring.")


# ============================================================================
# Results Display
# ============================================================================

if "last_score" in st.session_state:
    st.divider()
    st.header("📈 Results")
    render_score_card(st.session_state["last_score"])


# ============================================================================
# Score History (if viewing a specific job)
# ============================================================================

if selected_job_id:
    history = _fetch_score_history(selected_job_id)
    if history:
        st.divider()
        st.subheader("📜 Score History")
        st.caption(f"Previous scores for this job application")

        for i, score in enumerate(history):
            col1, col2, col3, col4 = st.columns([2, 2, 2, 4])
            with col1:
                color = "#2ecc71" if score["overall_score"] >= 70 else "#f39c12" if score["overall_score"] >= 50 else "#e74c3c"
                st.markdown(
                    f"<span style='font-size:24px; font-weight:bold; color:{color};'>{score['overall_score']:.0f}</span>",
                    unsafe_allow_html=True,
                )
            with col2:
                st.caption(f"Resume: {os.path.basename(score.get('resume_path', 'N/A'))}")
            with col3:
                st.caption(f"Scored: {score.get('scored_at', 'N/A')[:19]}")
            with col4:
                kw = score.get("keyword_score") or 0
                fmt = score.get("format_score") or 0
                exp = score.get("experience_score") or 0
                st.caption(f"KW: {kw:.0f} | Fmt: {fmt:.0f} | Exp: {exp:.0f}")
