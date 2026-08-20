"""
Cricket Performance Analysis — Streamlit application.

Table-based batter & bowler analysis on an uploaded ball-by-ball CSV.
Run with:
    streamlit run app.py

No charts or visualizations — tables, metrics and downloads only.
"""

import re

import pandas as pd
import streamlit as st

import analysis_engine as engine

st.set_page_config(page_title="Cricket Performance Analysis", layout="wide")


# ---------------------------------------------------------------------------
# Cached loading / preparation
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner="Reading CSV...")
def load_csv(file_bytes):
    import io
    return pd.read_csv(io.BytesIO(file_bytes), low_memory=False)


@st.cache_data(show_spinner="Preparing data...")
def prepare(df):
    cols = engine.detect_columns(df)
    work = engine.prepare_data(df, cols)
    return work, cols


# ---------------------------------------------------------------------------
# UI helpers
# ---------------------------------------------------------------------------

def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")


def render_table(title, df, key_prefix, player, note=None):
    """Show a table with a CSV download button. Hidden when empty."""
    st.subheader(title)
    if df is None or df.empty:
        st.info(note or f"No data available for {title}.")
        return
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button(
        label=f"Download {title} (CSV)",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=f"{slug(player)}_{slug(title)}.csv",
        mime="text/csv",
        key=f"{key_prefix}_{slug(title)}",
    )


def rename_striker(df):
    """Display the Striker column as 'Batter' in bowler-mode tables."""
    if df is not None and not df.empty and "Striker" in df.columns:
        return df.rename(columns={"Striker": "Batter"})
    return df


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("Cricket Performance Analysis")
st.caption("Table-Based Batter & Bowler Analysis")

# ---------------------------------------------------------------------------
# Sidebar — upload, analysis type, player selection
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Setup")
    uploaded = st.file_uploader("Upload ball-by-ball CSV", type=["csv"])

if uploaded is None:
    st.info("Upload a ball-by-ball CSV from the sidebar to begin.")
    st.stop()

try:
    raw_df = load_csv(uploaded.getvalue())
except Exception:
    st.error(
        "Could not read this file as a CSV. Please check that it is a valid, "
        "comma-separated file and try again."
    )
    st.stop()

if raw_df.empty:
    st.error("The uploaded CSV is empty. Please upload a file with data.")
    st.stop()

try:
    data, cols = prepare(raw_df)
except Exception:
    st.error(
        "The CSV was read, but the data could not be processed. Please check "
        "that it is a ball-by-ball cricket export."
    )
    st.stop()

col_a, col_b = st.columns(2)
col_a.metric("Rows", f"{len(raw_df):,}")
col_b.metric("Columns", len(raw_df.columns))

with st.sidebar:
    analysis_type = st.selectbox(
        "Analysis Type", ["Batter Analysis", "Bowler Analysis"]
    )

# ===========================================================================
# BATTER ANALYSIS
# ===========================================================================

if analysis_type == "Batter Analysis":
    if "Striker" not in data.columns:
        st.error(
            "No batter/striker column was found in this CSV. "
            "Expected a column like: Striker, Batter, Batsman."
        )
        st.stop()

    batters = engine.player_options(data, "Striker")
    if not batters:
        st.error("No batter names were found in the striker column.")
        st.stop()

    with st.sidebar:
        batter = st.selectbox("Select Batter", batters)

    batter_all = engine.filter_player(data, "Striker", batter)
    if batter_all.empty:
        st.warning(f'No deliveries found for batter "{batter}".')
        st.stop()

    # A batter cannot score off a wide, so wides are excluded from the
    # batting-perspective tables.
    batter_df = batter_all[batter_all["__Wides"] == 0]

    summary = engine.batter_summary(batter_df, batter)

    vs_bowler = engine.batter_table(
        batter_df, ["Bowler"], include_boundary_runs=True
    )
    shot_type = engine.batter_table(batter_df, ["Shot Type"])
    shot_conn = engine.batter_table(batter_df, ["Shot Connection"])
    bowler_shot = engine.batter_table(batter_df, ["Bowler", "Shot Type"])
    bowler_conn = engine.batter_table(batter_df, ["Bowler", "Shot Connection"])
    length_tbl = engine.batter_table(batter_df, ["Pitching Length"])
    line_tbl = engine.batter_table(batter_df, ["Pitching Line"])
    false_shot = engine.batter_table(
        batter_df, ["False Shot"], include_boundaries=False
    )
    feet_tbl = engine.batter_table(
        batter_df, ["Feet Movement"], include_boundaries=False
    )
    bowl_type = engine.batter_table(
        batter_df, ["Bowling Type"], include_boundaries=False
    )
    bowl_hand = engine.batter_table(
        batter_df, ["Bowling Hand"], include_boundaries=False
    )
    ball_by_ball = engine.drop_internal(batter_all)

    excel_bytes = engine.build_excel(
        {
            "Summary": summary,
            "Batter_vs_Bowler": vs_bowler,
            "Shot_Type": shot_type,
            "Shot_Connection": shot_conn,
            "Bowler_Shot_Type": bowler_shot,
            "Bowler_Connection": bowler_conn,
            "Pitching_Length": length_tbl,
            "Pitching_Line": line_tbl,
            "False_Shot": false_shot,
            "Feet_Movement": feet_tbl,
            "Bowling_Type": bowl_type,
            "Bowling_Hand": bowl_hand,
            "Ball_By_Ball": ball_by_ball,
        }
    )
    st.download_button(
        "Download Complete Analysis (Excel)",
        data=excel_bytes,
        file_name=f"{slug(batter)}_Cricket_Analysis.xlsx",
        mime=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
        key="bat_excel",
    )

    tab_summary, tab_opponent, tab_shot, tab_pitch, tab_bbb = st.tabs(
        ["Summary", "Opponent Analysis", "Shot Analysis",
         "Pitch Analysis", "Ball-by-Ball"]
    )

    with tab_summary:
        render_table("Batter Summary", summary, "bat", batter)

    with tab_opponent:
        render_table("Batter vs Bowler", vs_bowler, "bat", batter)
        render_table("Bowler + Shot Type", bowler_shot, "bat", batter)
        render_table("Bowler + Shot Connection", bowler_conn, "bat", batter)

    with tab_shot:
        render_table("Shot Type", shot_type, "bat", batter)
        render_table("Shot Connection", shot_conn, "bat", batter)
        render_table("False Shot", false_shot, "bat", batter)
        render_table("Feet Movement", feet_tbl, "bat", batter)

    with tab_pitch:
        render_table("Pitching Length", length_tbl, "bat", batter)
        render_table("Pitching Line", line_tbl, "bat", batter)
        render_table("Bowling Type", bowl_type, "bat", batter)
        render_table("Bowling Hand", bowl_hand, "bat", batter)

    with tab_bbb:
        render_table("Ball-by-Ball", ball_by_ball, "bat", batter)

# ===========================================================================
# BOWLER ANALYSIS
# ===========================================================================

else:
    if "Bowler" not in data.columns:
        st.error(
            "No bowler column was found in this CSV. "
            "Expected a column like: Bowler, Bowler Name."
        )
        st.stop()

    bowlers = engine.player_options(data, "Bowler")
    if not bowlers:
        st.error("No bowler names were found in the bowler column.")
        st.stop()

    with st.sidebar:
        bowler = st.selectbox("Select Bowler", bowlers)

    bowler_df = engine.filter_player(data, "Bowler", bowler)
    if bowler_df.empty:
        st.warning(f'No deliveries found for bowler "{bowler}".')
        st.stop()

    # Batting-perspective breakdowns (shots, strike rates) exclude wides —
    # a batter cannot play a scoring shot at a wide.
    bat_view = bowler_df[bowler_df["__Wides"] == 0]

    summary = engine.bowler_summary(bowler_df, bowler)

    vs_batter = rename_striker(engine.bowler_table(bowler_df, ["Striker"]))
    shot_type = rename_striker(
        engine.batter_table(bat_view, ["Striker", "Shot Type"])
    )
    shot_conn = rename_striker(
        engine.batter_table(bat_view, ["Striker", "Shot Connection"],
                            include_sr=False)
    )
    length_batter = rename_striker(
        engine.batter_table(bat_view, ["Striker", "Pitching Length"])
    )
    length_summary = engine.bowler_table(bowler_df, ["Pitching Length"])
    line_batter = rename_striker(
        engine.batter_table(bat_view, ["Striker", "Pitching Line"])
    )
    delivery_tbl = engine.bowler_table(bowler_df, ["Delivery Type"])
    false_shot = rename_striker(
        engine.batter_table(bat_view, ["Striker", "False Shot"],
                            include_boundaries=False, include_sr=False)
    )
    false_summary = engine.batter_table(
        bat_view, ["False Shot"], include_boundaries=False
    )
    bowl_type = engine.bowler_table(bowler_df, ["Bowling Type"])
    bowl_hand = engine.bowler_table(bowler_df, ["Bowling Hand"])
    wickets_tbl = engine.wicket_analysis(bowler_df, cols)
    ball_by_ball = engine.drop_internal(bowler_df)

    excel_bytes = engine.build_excel(
        {
            "Bowler_Summary": summary,
            "Bowler_vs_Batter": vs_batter,
            "Batter_Shot_Type": shot_type,
            "Batter_Connection": shot_conn,
            "Pitching_Length": length_batter,
            "Pitching_Length_Summary": length_summary,
            "Pitching_Line": line_batter,
            "Delivery_Type": delivery_tbl,
            "False_Shot": false_shot,
            "False_Shot_Summary": false_summary,
            "Bowling_Type": bowl_type,
            "Bowling_Hand": bowl_hand,
            "Wicket_Analysis": wickets_tbl,
            "Ball_By_Ball": ball_by_ball,
        }
    )
    st.download_button(
        "Download Complete Analysis (Excel)",
        data=excel_bytes,
        file_name=f"{slug(bowler)}_Bowling_Analysis.xlsx",
        mime=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
        key="bowl_excel",
    )

    tab_summary, tab_opponent, tab_pitch, tab_wicket, tab_bbb = st.tabs(
        ["Summary", "Opponent Analysis", "Pitch Analysis",
         "Wickets & Variation", "Ball-by-Ball"]
    )

    with tab_summary:
        render_table("Bowler Summary", summary, "bowl", bowler)

    with tab_opponent:
        render_table("Bowler vs Batter", vs_batter, "bowl", bowler)
        render_table("Bowler + Shot Type", shot_type, "bowl", bowler)
        render_table("Bowler + Shot Connection", shot_conn, "bowl", bowler)
        render_table("False Shot Analysis", false_shot, "bowl", bowler)
        render_table("False Shot Summary", false_summary, "bowl", bowler)

    with tab_pitch:
        render_table("Bowler + Pitching Length", length_batter, "bowl", bowler)
        render_table("Pitching Length Summary", length_summary, "bowl", bowler)
        render_table("Bowler + Pitching Line", line_batter, "bowl", bowler)
        render_table("Delivery Type", delivery_tbl, "bowl", bowler)

    with tab_wicket:
        if not wickets_tbl.empty:
            render_table("Wicket Analysis", wickets_tbl, "bowl", bowler)
        else:
            st.subheader("Wicket Analysis")
            if engine.has_wicket_data(data):
                st.info(f"No wickets recorded on {bowler}'s deliveries.")
            else:
                st.info("Wicket information is not available in this CSV.")
        # Only rendered when the columns exist — hidden otherwise.
        if not bowl_type.empty:
            render_table("Bowling Type", bowl_type, "bowl", bowler)
        if not bowl_hand.empty:
            render_table("Bowling Hand", bowl_hand, "bowl", bowler)

    with tab_bbb:
        st.subheader("Ball-by-Ball")
        filtered = ball_by_ball
        filter_cols = [
            ("Striker", "Batter"),
            ("Shot Type", "Shot Type"),
            ("Shot Connection", "Shot Connection"),
            ("Pitching Length", "Pitching Length"),
            ("Pitching Line", "Pitching Line"),
            ("Delivery Type", "Delivery Type"),
        ]
        available = [
            (c, label) for c, label in filter_cols if c in filtered.columns
        ]
        if available:
            with st.expander("Filters", expanded=False):
                for column, label in available:
                    options = sorted(
                        filtered[column].dropna().astype(str).unique().tolist()
                    )
                    selected = st.multiselect(
                        label, options, key=f"bbb_filter_{slug(column)}"
                    )
                    if selected:
                        filtered = filtered[
                            filtered[column].astype(str).isin(selected)
                        ]
        if filtered.empty:
            st.warning("No deliveries match the selected filters.")
        else:
            st.dataframe(filtered, width="stretch", hide_index=True)
            st.download_button(
                "Download Ball-by-Ball (CSV)",
                data=filtered.to_csv(index=False).encode("utf-8"),
                file_name=f"{slug(bowler)}_Ball_By_Ball.csv",
                mime="text/csv",
                key="bowl_bbb_download",
            )
