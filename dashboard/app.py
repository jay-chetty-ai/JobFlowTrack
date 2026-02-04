"""JobFlowTrack Streamlit Dashboard — main app entrypoint."""

import streamlit as st

st.set_page_config(
    page_title="JobFlowTrack",
    page_icon="🦅",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🦅 JobFlowTrack")
st.subheader("Intelligent Job Application Tracker")

st.markdown("""
Welcome to **JobFlowTrack** — your personal job application tracking dashboard.

### Quick Links
- **📋 Applications** — Manage your job applications
- **📊 Analytics** — View pipeline metrics *(coming Phase 4)*
- **🎯 ATS Scorer** — Score your resume against a JD
- **📧 Emails** — Monitor recruiter emails *(coming Phase 3)*
- **✏️ Drafts** — Review AI-generated replies *(coming Phase 4)*
- **📄 Resumes** — Manage resume versions

Use the sidebar to navigate between pages.
""")

st.info("💡 Make sure the FastAPI backend is running on port 8000.")
