"""Analytics page — charts, funnel, trends, and key metrics."""

import streamlit as st
import httpx
import pandas as pd

API_BASE = "http://localhost:8000/api/v1"

st.set_page_config(page_title="Analytics - JobFlowTrack", page_icon="📊", layout="wide")
st.title("📊 Analytics Dashboard")


def fetch(endpoint: str, params: dict | None = None) -> dict | None:
    """Fetch data from the API, returning None on failure."""
    try:
        resp = httpx.get(f"{API_BASE}{endpoint}", params=params or {}, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except httpx.ConnectError:
        pass
    return None


# ── Key Metric Cards ─────────────────────────────────────────────────────

summary = fetch("/analytics/summary")
if summary:
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Applications", summary["total_applications"])
    with col2:
        st.metric("Response Rate", f"{summary['response_rate']}%")
    with col3:
        st.metric("Offers", summary["offers"])
    with col4:
        st.metric("Active", summary["active_applications"])

    # Average days per stage
    avg_days = summary.get("avg_days_per_stage", {})
    if avg_days:
        st.subheader("⏱️ Average Days Per Stage")
        cols = st.columns(len(avg_days))
        for i, (stage, days) in enumerate(avg_days.items()):
            with cols[i]:
                st.metric(stage.replace("_", " ").title(), f"{days}d")

    st.divider()

# ── Applications Per Week ────────────────────────────────────────────────

st.subheader("📅 Applications Per Week")
weeks_back = st.slider("Weeks to show", 4, 52, 12, key="weeks_apps")
apps_data = fetch("/analytics/applications-per-week", {"weeks": weeks_back})
if apps_data and apps_data["weeks"]:
    df = pd.DataFrame({"Week": apps_data["weeks"], "Applications": apps_data["counts"]})
    st.bar_chart(df.set_index("Week"))
else:
    st.info("No application data yet.")

st.divider()

# ── Status Funnel ────────────────────────────────────────────────────────

st.subheader("🔽 Status Funnel")
funnel_data = fetch("/analytics/status-funnel")
if funnel_data and funnel_data["funnel"]:
    funnel = funnel_data["funnel"]
    pipeline_order = [
        "applied", "screening", "phone_screen", "interview",
        "technical", "final", "offer",
    ]
    # Show pipeline stages as horizontal bar chart
    stages = [s for s in pipeline_order if funnel.get(s, 0) > 0]
    counts = [funnel.get(s, 0) for s in stages]
    if stages:
        df = pd.DataFrame({"Stage": stages, "Count": counts})
        st.bar_chart(df.set_index("Stage"))

    # Terminal statuses
    terminal = {s: funnel.get(s, 0) for s in ["rejected", "withdrawn", "ghosted"] if funnel.get(s, 0) > 0}
    if terminal:
        st.caption("Terminal statuses:")
        cols = st.columns(len(terminal))
        for i, (status, count) in enumerate(terminal.items()):
            with cols[i]:
                st.metric(status.title(), count)
else:
    st.info("No status history data yet.")

st.divider()

# ── Source Effectiveness ─────────────────────────────────────────────────

st.subheader("📡 Source Effectiveness")
source_data = fetch("/analytics/source-effectiveness")
if source_data and source_data["sources"]:
    sources = source_data["sources"]
    df = pd.DataFrame(sources)
    if not df.empty:
        col1, col2 = st.columns(2)
        with col1:
            st.write("**Applications by Source**")
            chart_df = df[["source", "total"]].set_index("source")
            st.bar_chart(chart_df)
        with col2:
            st.write("**Response Rate by Source**")
            rate_df = df[["source", "response_rate"]].set_index("source")
            st.bar_chart(rate_df)
else:
    st.info("No source data yet.")

st.divider()

# ── Response Rate Over Time ──────────────────────────────────────────────

st.subheader("📈 Response Rate Over Time")
weeks_rate = st.slider("Weeks to show", 4, 52, 12, key="weeks_rate")
rate_data = fetch("/analytics/response-rate-over-time", {"weeks": weeks_rate})
if rate_data and rate_data["weeks"]:
    df = pd.DataFrame({"Week": rate_data["weeks"], "Response Rate (%)": rate_data["rates"]})
    st.line_chart(df.set_index("Week"))
else:
    st.info("No response rate data yet.")

st.divider()

# ── Follow-up Reminders ─────────────────────────────────────────────────

st.subheader("⏰ Follow-Up Reminders")
stale_days = st.number_input("Flag after N days without response", min_value=1, max_value=90, value=7)
followup_data = fetch("/analytics/follow-up-needed", {"stale_days": stale_days})
if followup_data and followup_data["jobs"]:
    st.warning(f"🔔 {followup_data['count']} application(s) need follow-up!")
    for job in followup_data["jobs"]:
        st.write(
            f"- **{job['company']}** — {job['position']} | "
            f"Applied: {job['date_applied']} | "
            f"{job['days_since_applied']} days ago | "
            f"Status: `{job['status']}`"
        )
elif followup_data:
    st.success("✅ No applications need follow-up right now.")
else:
    st.info("Could not fetch follow-up data.")

# ── CSV Export ───────────────────────────────────────────────────────────

st.divider()
st.subheader("📥 Export Data")
if st.button("Download CSV Export"):
    try:
        resp = httpx.get(f"{API_BASE}/jobs/export/csv", timeout=30)
        if resp.status_code == 200:
            st.download_button(
                label="💾 Save CSV",
                data=resp.content,
                file_name="jobflowtrack_export.csv",
                mime="text/csv",
            )
        else:
            st.error(f"Export failed: {resp.status_code}")
    except httpx.ConnectError:
        st.error("Cannot connect to API.")
