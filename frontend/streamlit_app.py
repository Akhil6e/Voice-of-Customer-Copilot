from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from utils.api_client import (
    ApiError,
    INDICATOR_EMOJI,
    SEVERITY_COLORS,
    clear_batches,
    create_batch,
    delete_batch,
    get_analysis,
    health,
    list_analyses,
    list_batches,
    run_analyze,
)

SEED_DIR = Path(__file__).resolve().parent.parent / "seed"
SOURCE_TYPES = ["App Store Review", "Support Ticket", "Sales Call", "User Interview", "Other"]
SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}

st.set_page_config(page_title="Voice of Customer Copilot", page_icon="🗣️", layout="wide")


def count_feedback_items(content: str) -> int:
    blocks = [b for b in content.split("\n\n") if b.strip()]
    if len(blocks) <= 1:
        blocks = [line for line in content.split("\n") if line.strip()]
    return len(blocks)


def load_seed_batch(source_type: str, filename: str):
    path = SEED_DIR / filename
    content = path.read_text(encoding="utf-8")
    create_batch(source_type, content)
    st.rerun()


def render_severity_badge(severity: str):
    color = SEVERITY_COLORS.get(severity, "#888888")
    st.markdown(
        f"<span style='background-color:{color};color:white;padding:2px 10px;"
        f"border-radius:12px;font-size:0.8em;font-weight:600'>{severity}</span>",
        unsafe_allow_html=True,
    )


def render_theme_bar_chart(themes: list):
    if not themes:
        return
    df = pd.DataFrame(
        [
            {
                "Theme": t.get("name", "Untitled"),
                "Frequency": t.get("frequency", 0),
                "Severity": t.get("severity", "Medium"),
            }
            for t in themes
        ]
    ).sort_values("Frequency", ascending=True)

    fig = px.bar(
        df,
        x="Frequency",
        y="Theme",
        color="Severity",
        orientation="h",
        color_discrete_map=SEVERITY_COLORS,
        category_orders={"Severity": ["Low", "Medium", "High", "Critical"]},
        text="Frequency",
        height=max(320, 46 * len(df)),
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(
        margin=dict(l=10, r=10, t=10, b=10),
        legend_title_text="Severity",
        xaxis_title="Frequency (feedback items mentioning theme)",
        yaxis_title="",
    )
    st.plotly_chart(fig, use_container_width=True)


def render_analysis(analysis: dict):
    for w in analysis.get("warnings", []):
        st.warning(w)

    if analysis.get("is_malformed") or not analysis.get("output"):
        st.error(
            "The AI response could not be parsed as valid JSON, even after a retry. "
            "Showing the raw response below so nothing is lost."
        )
        st.code(analysis.get("raw_text") or "(no response text)", language="text")
        return

    output = analysis["output"]
    themes = output.get("themes", [])
    churn_signals = output.get("churn_signals", [])

    st.markdown("#### Themes by frequency")
    render_theme_bar_chart(themes)

    st.markdown("#### Theme details")
    themes_sorted = sorted(themes, key=lambda t: t.get("frequency", 0), reverse=True)
    for theme in themes_sorted:
        with st.expander(f"{theme.get('name', 'Untitled theme')}  ·  {theme.get('frequency', 0)} mentions"):
            render_severity_badge(theme.get("severity", "Medium"))
            st.markdown(f"**{theme.get('description', '')}**")
            st.markdown(f"**Recommended action:** {theme.get('recommended_action', 'N/A')}")
            if theme.get("justification"):
                st.caption(theme["justification"])
            st.markdown("**Evidence:**")
            for q in theme.get("quotes", []):
                st.markdown(f"> “{q.get('text', '')}”\n>\n> — *{q.get('source_type', 'Unknown source')}*")

    st.markdown("#### 🚨 Churn Signals")
    if churn_signals:
        st.error(f"{len(churn_signals)} churn signal(s) detected in this feedback batch.")
        for signal in churn_signals:
            st.markdown(
                f"> “{signal.get('quote', '')}”\n>\n"
                f"> — *{signal.get('source_type', 'Unknown source')}* — {signal.get('reason', '')}"
            )
    else:
        st.success("No explicit churn signals detected.")

    st.markdown("#### 🗺️ Roadmap Summary")
    roadmap_themes = [
        t for t in themes if t.get("recommended_action") in ("Quick Fix", "Roadmap Item")
    ]
    roadmap_themes.sort(key=lambda t: SEVERITY_ORDER.get(t.get("severity", "Medium"), 2))
    if roadmap_themes:
        df = pd.DataFrame(
            [
                {
                    "Theme": t.get("name"),
                    "Severity": t.get("severity"),
                    "Action": t.get("recommended_action"),
                    "Frequency": t.get("frequency"),
                }
                for t in roadmap_themes
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.caption("No themes were flagged as Quick Fix or Roadmap Item.")


st.title("🗣️ Voice of Customer Copilot")
st.caption("Turn messy customer feedback into structured, cited, actionable product insights.")

if not health():
    st.error(
        "Cannot reach the backend API. Make sure it's running "
        "(`uvicorn app.main:app --reload` from the `backend/` folder)."
    )

left, right = st.columns([4, 5], gap="large")

with left:
    st.subheader("1. Add Feedback")

    seed_col1, seed_col2 = st.columns(2)
    with seed_col1:
        if st.button("📥 Load Zomato Reviews sample", use_container_width=True):
            load_seed_batch("App Store Review", "zomato_reviews.txt")
    with seed_col2:
        if st.button("📥 Load SaaS Tickets sample", use_container_width=True):
            load_seed_batch("Support Ticket", "saas_tickets.txt")

    with st.form("add_batch_form", clear_on_submit=True):
        source_type = st.selectbox("Source type", SOURCE_TYPES)
        content = st.text_area(
            "Paste raw feedback",
            height=220,
            placeholder="Paste reviews, tickets, call notes, or interview transcripts here. "
            "Separate individual feedback items with a blank line.",
        )
        submitted = st.form_submit_button("➕ Add batch", type="primary", use_container_width=True)
        if submitted:
            if not content.strip():
                st.error("Please paste some feedback before adding a batch.")
            else:
                try:
                    create_batch(source_type, content)
                    st.rerun()
                except ApiError as e:
                    st.error(f"Failed to add batch: {e}")

    st.markdown("---")
    st.markdown("**Added batches**")

    try:
        batches = list_batches()
    except ApiError as e:
        batches = []
        st.error(f"Failed to load batches: {e}")

    if not batches:
        st.caption("No batches yet. Add one above or load a seed dataset.")
    else:
        total_items = sum(count_feedback_items(b["content"]) for b in batches)
        for b in batches:
            row = st.columns([3, 2, 2, 1])
            row[0].markdown(f"**{b['source_type']}**")
            row[1].caption(f"{b['char_count']:,} chars")
            row[2].caption(f"~{count_feedback_items(b['content'])} items")
            if row[3].button("🗑️", key=f"del_{b['id']}", help="Delete this batch"):
                delete_batch(b["id"])
                st.rerun()

        st.caption(f"Total estimated feedback items across all batches: **{total_items}**")
        if total_items < 5:
            st.warning(
                "VoC analysis works best with 20+ feedback items. Results may not be "
                "statistically meaningful."
            )
        elif total_items < 20:
            st.info(
                "You have fewer than 20 feedback items. Results may not be fully "
                "statistically meaningful, but analysis will still run."
            )

        if st.button("Clear all batches", use_container_width=True):
            clear_batches()
            st.rerun()

with right:
    st.subheader("2. Analysis")

    top_row = st.columns([1, 2])
    with top_row[0]:
        analyze_clicked = st.button("🔍 Analyze", type="primary", use_container_width=True)

    if analyze_clicked:
        try:
            with st.spinner("Analyzing feedback with Claude... this can take a minute for larger datasets."):
                result = run_analyze()
            st.session_state["viewing_analysis_id"] = result["id"]
            st.toast("Analysis complete!", icon="✅")
        except ApiError as e:
            st.error(f"Analysis failed: {e}")

    try:
        past_analyses = list_analyses()
    except ApiError:
        past_analyses = []

    with top_row[1]:
        if past_analyses:
            ids = [a["id"] for a in past_analyses]
            labels = {
                a["id"]: f"#{a['id']} — {a['created_at'][:19].replace('T', ' ')} "
                f"({a['theme_count']} themes{' — malformed' if a['is_malformed'] else ''})"
                for a in past_analyses
            }
            default_id = st.session_state.get("viewing_analysis_id", ids[0])
            if default_id not in ids:
                default_id = ids[0]
            chosen_id = st.selectbox(
                "View analysis",
                options=ids,
                index=ids.index(default_id),
                format_func=lambda i: labels[i],
            )
            st.session_state["viewing_analysis_id"] = chosen_id

    viewing_id = st.session_state.get("viewing_analysis_id")
    if viewing_id:
        try:
            analysis = get_analysis(viewing_id)
            render_analysis(analysis)
        except ApiError as e:
            st.error(f"Failed to load analysis: {e}")
    else:
        st.info("Add feedback batches on the left, then click **Analyze** to generate insights.")
