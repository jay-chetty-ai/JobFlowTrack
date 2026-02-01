"""ATS score display card component.

Renders a rich score visualization with:
- Overall score (large, color-coded)
- Category breakdown with progress bars
- Matched/missing keywords
- Suggestions
- LLM analysis narrative
"""

import streamlit as st


def _score_color(score: float) -> str:
    """Return a color hex based on score range."""
    if score >= 80:
        return "#2ecc71"  # green
    elif score >= 60:
        return "#f39c12"  # orange
    elif score >= 40:
        return "#e67e22"  # dark orange
    else:
        return "#e74c3c"  # red


def _score_grade(score: float) -> str:
    """Return a letter grade for the score."""
    if score >= 90:
        return "A+"
    elif score >= 85:
        return "A"
    elif score >= 80:
        return "A-"
    elif score >= 75:
        return "B+"
    elif score >= 70:
        return "B"
    elif score >= 65:
        return "B-"
    elif score >= 60:
        return "C+"
    elif score >= 55:
        return "C"
    elif score >= 50:
        return "C-"
    elif score >= 40:
        return "D"
    else:
        return "F"


def render_overall_score(score: float):
    """Render the big overall score display."""
    color = _score_color(score)
    grade = _score_grade(score)

    st.markdown(
        f"""
        <div style="text-align: center; padding: 20px;">
            <div style="font-size: 72px; font-weight: bold; color: {color};">{score:.0f}</div>
            <div style="font-size: 24px; color: {color};">Grade: {grade}</div>
            <div style="font-size: 14px; color: #888;">ATS Compatibility Score (0-100)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_category_breakdown(breakdown: dict):
    """Render category-by-category score breakdown with progress bars."""
    st.subheader("📊 Category Breakdown")

    labels = {
        "keyword_match": ("🔑 Keyword Match", 0.40),
        "skills_match": ("🛠️ Skills Match", 0.20),
        "experience_relevance": ("💼 Experience Relevance", 0.15),
        "format_readability": ("📄 Format & Readability", 0.10),
        "action_verbs_metrics": ("💪 Action Verbs & Metrics", 0.10),
        "education_match": ("🎓 Education Match", 0.05),
    }

    for key, (label, weight) in labels.items():
        score = breakdown.get(key, 0)
        col1, col2, col3 = st.columns([3, 5, 1])
        with col1:
            st.markdown(f"**{label}** ({int(weight * 100)}%)")
        with col2:
            st.progress(min(score / 100, 1.0))
        with col3:
            color = _score_color(score)
            st.markdown(f"<span style='color:{color}; font-weight:bold;'>{score:.0f}</span>", unsafe_allow_html=True)


def render_keywords(matched: list[str], missing: list[str]):
    """Render matched and missing keywords."""
    st.subheader("🔍 Keyword Analysis")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown(f"**✅ Matched Keywords ({len(matched)})**")
        if matched:
            tags = " ".join(
                f'<span style="background:#2ecc71; color:white; padding:3px 8px; border-radius:12px; margin:2px; display:inline-block; font-size:13px;">{kw}</span>'
                for kw in matched
            )
            st.markdown(tags, unsafe_allow_html=True)
        else:
            st.caption("No keywords matched")

    with col2:
        st.markdown(f"**❌ Missing Keywords ({len(missing)})**")
        if missing:
            tags = " ".join(
                f'<span style="background:#e74c3c; color:white; padding:3px 8px; border-radius:12px; margin:2px; display:inline-block; font-size:13px;">{kw}</span>'
                for kw in missing
            )
            st.markdown(tags, unsafe_allow_html=True)
        else:
            st.caption("All keywords matched! 🎉")


def render_suggestions(suggestions: list[str]):
    """Render improvement suggestions."""
    if not suggestions:
        return

    st.subheader("💡 Suggestions")
    for i, suggestion in enumerate(suggestions, 1):
        st.markdown(f"**{i}.** {suggestion}")


def render_llm_analysis(narrative: str):
    """Render the LLM deep analysis narrative."""
    if not narrative:
        return

    st.subheader("🤖 AI Deep Analysis")
    st.info(narrative)


def render_score_card(data: dict):
    """Render the full score card from API response data.

    Args:
        data: The scoring API response dict with all score fields.
    """
    render_overall_score(data["overall_score"])

    st.divider()
    render_category_breakdown(data.get("category_breakdown", {}))

    st.divider()
    render_keywords(
        data.get("skills_matched", []),
        data.get("skills_missing", []),
    )

    st.divider()
    render_suggestions(data.get("suggestions", []))

    if data.get("llm_analysis"):
        st.divider()
        render_llm_analysis(data["llm_analysis"])
