import pandas as pd
import streamlit as st

from utils.api_client import ApiError, INDICATOR_EMOJI, get_evals, list_analyses

st.set_page_config(page_title="Evals — Voice of Customer Copilot", page_icon="📊", layout="wide")

st.title("📊 Evals")
st.caption(
    "Automated checks that catch what a generic summarizer would miss: hallucinated quotes, "
    "duplicate themes, vague descriptions, and ignored feedback."
)

try:
    analyses = list_analyses()
except ApiError as e:
    st.error(f"Failed to load analyses: {e}")
    st.stop()

if not analyses:
    st.info("No analyses yet. Go to the main page, add some feedback, and click Analyze.")
    st.stop()

ids = [a["id"] for a in analyses]
labels = {
    a["id"]: f"#{a['id']} — {a['created_at'][:19].replace('T', ' ')} "
    f"({a['theme_count']} themes{' — malformed JSON' if a['is_malformed'] else ''})"
    for a in analyses
}
chosen_id = st.selectbox("Select an analysis to evaluate", options=ids, format_func=lambda i: labels[i])

malformed = next((a["is_malformed"] for a in analyses if a["id"] == chosen_id), False)
if malformed:
    st.error(
        "This analysis returned malformed JSON and has no parsed output — there's nothing to evaluate."
    )
    st.stop()

try:
    evals = get_evals(chosen_id)
except ApiError as e:
    st.error(f"Failed to load evals: {e}")
    st.stop()

grounding = evals["grounding"]
overlap = evals["theme_overlap"]
vague = evals["vague_specific"]
coverage = evals["coverage"]

st.markdown("### Summary")
summary_df = pd.DataFrame(
    [
        {
            "Check": "Grounding (quote hallucination)",
            "Indicator": INDICATOR_EMOJI[grounding["indicator"]],
            "Result": f"{grounding['score_pct']}% grounded ({grounding['verified']}/{grounding['total_quotes']} quotes verified)",
        },
        {
            "Check": "Theme overlap (possible duplicates)",
            "Indicator": INDICATOR_EMOJI[overlap["indicator"]],
            "Result": f"{overlap['duplicate_count']} possibly-duplicate theme pair(s) found",
        },
        {
            "Check": "Vague vs. specific themes",
            "Indicator": INDICATOR_EMOJI[vague["indicator"]],
            "Result": f"{vague['vague_count']} vague / {vague['specific_count']} specific (of {vague['total_themes']} themes)",
        },
        {
            "Check": "Coverage (input cited in themes)",
            "Indicator": INDICATOR_EMOJI[coverage["indicator"]],
            "Result": f"{coverage['coverage_pct']}% coverage ({coverage['covered_items']}/{coverage['total_items']} feedback items cited)",
        },
    ]
)
st.dataframe(summary_df, use_container_width=True, hide_index=True)

st.markdown("---")

col1, col2 = st.columns(2)

with col1:
    st.markdown("### 🔎 Grounding check")
    st.metric("Grounding score", f"{grounding['score_pct']}%")
    st.caption(
        f"Total quotes cited: {grounding['total_quotes']} · Verified in source: {grounding['verified']} "
        f"· Not found (hallucinated): {grounding['hallucinated_count']}"
    )
    if grounding["not_found"]:
        with st.expander(f"⚠️ {len(grounding['not_found'])} hallucinated quote(s)"):
            for item in grounding["not_found"]:
                st.markdown(f"- *\"{item['quote']}\"* — from `{item['context']}`")
    else:
        st.success("Every cited quote was found verbatim in the source feedback.")

    st.markdown("### 🧩 Theme overlap check")
    if overlap["duplicate_pairs"]:
        st.warning(f"{overlap['duplicate_count']} theme pair(s) share more than 60% of their quotes.")
        df = pd.DataFrame(overlap["duplicate_pairs"])
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.success("No duplicate/overlapping themes detected.")

with col2:
    st.markdown("### ✏️ Vague vs. specific check")
    st.metric("Vague themes", f"{vague['vague_count']} / {vague['total_themes']}")
    if vague["vague_themes"]:
        with st.expander("View vague theme descriptions"):
            for t in vague["vague_themes"]:
                st.markdown(f"- **{t['theme']}** ({t['word_count']} words): _{t['description']}_")
    else:
        st.success("All theme descriptions are specific and detailed.")

    st.markdown("### 📈 Coverage check")
    st.metric("Coverage", f"{coverage['coverage_pct']}%")
    st.caption(
        f"{coverage['covered_items']} of {coverage['total_items']} input feedback items were "
        "cited in at least one theme or churn signal."
    )
    if coverage["flagged"]:
        st.error("Coverage is below 50% — the AI may be ignoring a significant portion of the data.")
    else:
        st.success("Coverage looks healthy.")
