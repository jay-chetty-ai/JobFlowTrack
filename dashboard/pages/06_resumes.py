"""Resumes page — upload, view, and manage resume versions."""

import os

import streamlit as st
import httpx

API_BASE = "http://localhost:8000/api/v1"

st.set_page_config(page_title="Resumes - JobFlowTrack", page_icon="📄", layout="wide")
st.title("📄 Resume Manager")
st.caption("Upload and manage your resume versions. Mark one as your master resume.")


# ============================================================================
# Upload Section
# ============================================================================

st.subheader("📤 Upload New Resume")

with st.form("upload_resume_form"):
    uploaded_file = st.file_uploader("Choose a PDF file", type=["pdf"])
    col1, col2 = st.columns(2)
    with col1:
        resume_name = st.text_input(
            "Resume Name",
            placeholder="e.g., Security_Architect_v3",
            help="Leave blank to use the filename.",
        )
    with col2:
        is_master = st.checkbox(
            "⭐ Set as Master Resume",
            help="Mark this as your primary/base resume.",
        )

    submitted = st.form_submit_button("Upload Resume")
    if submitted:
        if not uploaded_file:
            st.error("Please select a PDF file.")
        else:
            try:
                data = {"is_master": str(is_master).lower()}
                if resume_name:
                    data["name"] = resume_name

                resp = httpx.post(
                    f"{API_BASE}/resumes/",
                    files={"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")},
                    data=data,
                    timeout=30,
                )
                if resp.status_code == 201:
                    result = resp.json()
                    st.success(f"✅ Uploaded: **{result['name']}** (ID: {result['id']})")
                    st.rerun()
                else:
                    st.error(f"Upload failed: {resp.json().get('detail', resp.text)}")
            except httpx.ConnectError:
                st.error("❌ Cannot connect to API. Is the backend running?")


# ============================================================================
# Resume List
# ============================================================================

st.divider()
st.subheader("📋 Your Resumes")

try:
    resp = httpx.get(f"{API_BASE}/resumes/", timeout=10)
    if resp.status_code == 200:
        data = resp.json()
        resumes = data.get("resumes", [])
        total = data.get("total", 0)

        st.caption(f"{total} resume(s) stored")

        if not resumes:
            st.info("No resumes uploaded yet. Upload one above!")
        else:
            for resume in resumes:
                master_badge = " ⭐ **MASTER**" if resume.get("is_master") else ""
                with st.expander(
                    f"📄 **{resume['name']}**{master_badge}  |  ID: {resume['id']}  |  {resume.get('created_at', '')[:10]}"
                ):
                    col1, col2, col3 = st.columns([3, 3, 2])
                    with col1:
                        st.write(f"**Name:** {resume['name']}")
                        st.write(f"**Created:** {resume.get('created_at', 'N/A')[:19]}")
                    with col2:
                        file_path = resume.get("file_path", "")
                        st.write(f"**File:** {os.path.basename(file_path)}")
                        st.write(f"**Master:** {'Yes ⭐' if resume.get('is_master') else 'No'}")
                    with col3:
                        if st.button(
                            "🗑️ Delete",
                            key=f"del_resume_{resume['id']}",
                            type="secondary",
                        ):
                            try:
                                del_resp = httpx.delete(
                                    f"{API_BASE}/resumes/{resume['id']}",
                                    timeout=10,
                                )
                                if del_resp.status_code == 204:
                                    st.success("Deleted!")
                                    st.rerun()
                                else:
                                    st.error(f"Delete failed: {del_resp.text}")
                            except httpx.ConnectError:
                                st.error("Cannot connect to API.")
    else:
        st.error(f"API error: {resp.status_code}")
except httpx.ConnectError:
    st.error("❌ Cannot connect to the JobFlowTrack API. Make sure the backend is running on port 8000.")
except Exception as e:
    st.error(f"Error: {e}")
