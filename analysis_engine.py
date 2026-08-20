"""
Reusable cricket analysis functions.

Shared by:
  - cricket_batter_analysis.py (original CLI script)
  - app.py (Streamlit application)

Column helpers (norm / find_col / numeric / add_metrics / group_analysis)
were moved here unchanged from cricket_batter_analysis.py so both entry
points use the same logic.
"""

import io
import re

import pandas as pd


# ---------------------------------------------------------------------------
# Helpers moved from cricket_batter_analysis.py
# ---------------------------------------------------------------------------

def norm(x):
    return re.sub(r"[^a-z0-9]+", "", str(x).lower())


def find_col(df, candidates, required=False, exact_only=False):
    normalized = {norm(c): c for c in df.columns}

    # Exact normalized match
    for candidate in candidates:
        if norm(candidate) in normalized:
            return normalized[norm(candidate)]

    if not exact_only:
        # Partial match
        for candidate in candidates:
            nc = norm(candidate)
            for ncol, original in normalized.items():
                if nc in ncol or ncol in nc:
                    return original

    if required:
        raise ValueError(
            f"Required column not found. Tried: {candidates}\n"
            f"Available columns: {list(df.columns)}"
        )
    return None


def numeric(df, col):
    if col is None:
        return pd.Series(0, index=df.index, dtype=float)
    return pd.to_numeric(df[col], errors="coerce").fillna(0)


def add_metrics(grouped):
    if "Balls" in grouped.columns:
        grouped["Strike Rate"] = (
            grouped["Runs"] / grouped["Balls"].replace(0, pd.NA) * 100
        ).round(2)
    return grouped


def group_analysis(df, dimensions):
    """Legacy batter grouping used by the original CLI script."""
    dimensions = [d for d in dimensions if d and d in df.columns]
    if not dimensions:
        return pd.DataFrame()

    result = (
        df.groupby(dimensions, dropna=False)
        .agg(
            Balls=("__BatterBalls", "count"),
            Runs=("__BatterRuns", "sum"),
            Fours=("__Four", "sum"),
            Sixes=("__Six", "sum"),
        )
        .reset_index()
    )

    result["Boundary Runs"] = result["Fours"] * 4 + result["Sixes"] * 6
    return add_metrics(result)


# ---------------------------------------------------------------------------
# Column detection
# ---------------------------------------------------------------------------

COLUMN_CANDIDATES = {
    "striker": ["Striker", "Batter", "Batsman", "Batter Name", "Striker Name"],
    "bowler": ["Bowler", "Bowler Name"],
    "batter_runs": ["Batter Runs", "Batter Run", "Runs Batter", "Batsman Runs"],
    "runs": ["Runs", "Total Runs", "Runs Off Bat"],
    "wides": ["Wides", "Wide"],
    "no_balls": ["No Balls", "No Ball", "Noballs"],
    "byes": ["Byes", "Bye"],
    "leg_byes": ["Leg Byes", "Legbyes", "Leg Bye"],
    "shot_type": ["Shot Type", "Batter Shot Type"],
    "shot_connection": ["Shot Connection", "Connection", "Contact Quality"],
    "false_shot": ["False Shot", "FalseShot"],
    "feet": ["Feet Movement", "Foot Movement"],
    "length": ["Pitching Length", "Pitch Length"],
    "line": ["Pitching Line", "Pitch Line"],
    "delivery": ["Delivery Type", "Ball Type"],
    "bowling_type": ["Bowling Type", "Bowler Type"],
    "bowling_hand": ["Bowling Hand", "Bowler Hand"],
    "dismissal_type": ["Dismissal Type", "Dismissal", "Wicket Type", "How Out"],
    "player_out": ["Dismissed Batter", "Player Out", "Batter Out"],
    "wicket_flag": ["Wicket", "Is Wicket", "Wickets"],
}

# Display names used for renamed columns in the app tables.
STABLE_NAMES = {
    "striker": "Striker",
    "bowler": "Bowler",
    "shot_type": "Shot Type",
    "shot_connection": "Shot Connection",
    "false_shot": "False Shot",
    "feet": "Feet Movement",
    "length": "Pitching Length",
    "line": "Pitching Line",
    "delivery": "Delivery Type",
    "bowling_type": "Bowling Type",
    "bowling_hand": "Bowling Hand",
}


def detect_columns(df):
    """Detect every known column. Returns {key: actual column name or None}."""
    cols = {}
    for key, candidates in COLUMN_CANDIDATES.items():
        # Wicket flag must not partial-match e.g. "Fall Of Wickets".
        exact_only = key == "wicket_flag"
        cols[key] = find_col(df, candidates, required=False, exact_only=exact_only)
    return cols


# ---------------------------------------------------------------------------
# Wicket helpers
# ---------------------------------------------------------------------------

_NON_BOWLER_DISMISSALS = (
    "runout",
    "retired",
    "obstruct",
    "timedout",
    "handled",
    "hittheballtwice",
    "absent",
)


def is_bowler_wicket(dismissal):
    """True when the dismissal is credited to the bowler."""
    d = norm(dismissal)
    if not d or d in ("nan", "none", "no", "0", "false"):
        return False
    return not any(k in d for k in _NON_BOWLER_DISMISSALS)


def is_wicket_value(value):
    """True when a dismissal/wicket cell records a wicket of any kind."""
    d = norm(value)
    return bool(d) and d not in ("nan", "none", "no", "0", "false")


# ---------------------------------------------------------------------------
# Data preparation
# ---------------------------------------------------------------------------

def prepare_data(df, cols):
    """
    Add internal calculation columns and rename detected analysis columns to
    stable display names. Returns a new dataframe.

    Internal columns:
      __TotalRuns    total runs off the delivery
      __BatterRuns   runs off the bat
      __LegalBall    1 when the delivery is neither a wide nor a no-ball
      __Four/__Six   batter boundary flags
      __Conceded     runs charged to the bowler (excludes byes / leg byes)
      __IsWicket     any dismissal on the delivery
      __BowlerWicket dismissal credited to the bowler (excludes run outs etc.)
      __Dismissal    dismissal description (empty string when none)
    """
    work = df.copy()

    work["__TotalRuns"] = numeric(work, cols.get("runs"))
    if cols.get("batter_runs"):
        work["__BatterRuns"] = numeric(work, cols.get("batter_runs"))
    else:
        work["__BatterRuns"] = work["__TotalRuns"]

    wides = numeric(work, cols.get("wides"))
    no_balls = numeric(work, cols.get("no_balls"))
    byes = numeric(work, cols.get("byes"))
    leg_byes = numeric(work, cols.get("leg_byes"))

    work["__Wides"] = wides
    work["__NoBalls"] = no_balls
    work["__LegalBall"] = ((wides == 0) & (no_balls == 0)).astype(int)

    work["__Four"] = (work["__BatterRuns"] == 4).astype(int)
    work["__Six"] = (work["__BatterRuns"] == 6).astype(int)

    # Runs charged to the bowler: byes and leg byes are never the bowler's.
    if cols.get("runs"):
        work["__Conceded"] = work["__TotalRuns"] - byes - leg_byes
    else:
        # No total-runs column: approximate with bat runs + wide/no-ball runs.
        work["__Conceded"] = work["__BatterRuns"] + wides + no_balls

    # Wickets
    if cols.get("dismissal_type"):
        dismissal = work[cols["dismissal_type"]].astype(str)
        work["__Dismissal"] = dismissal.where(
            dismissal.map(is_wicket_value), ""
        )
    elif cols.get("wicket_flag"):
        flag = work[cols["wicket_flag"]].astype(str)
        work["__Dismissal"] = flag.where(flag.map(is_wicket_value), "")
        work["__Dismissal"] = work["__Dismissal"].where(
            work["__Dismissal"] == "", "Wicket"
        )
    elif cols.get("player_out"):
        out = work[cols["player_out"]].astype(str)
        work["__Dismissal"] = out.where(out.map(is_wicket_value), "")
        work["__Dismissal"] = work["__Dismissal"].where(
            work["__Dismissal"] == "", "Wicket"
        )
    else:
        work["__Dismissal"] = ""

    work["__IsWicket"] = (work["__Dismissal"] != "").astype(int)
    work["__BowlerWicket"] = work["__Dismissal"].map(is_bowler_wicket).astype(int)

    # Rename analysis columns to stable display names.
    rename_map = {}
    for key, stable in STABLE_NAMES.items():
        actual = cols.get(key)
        if actual and actual != stable and stable not in work.columns:
            rename_map[actual] = stable
    work = work.rename(columns=rename_map)

    return work


INTERNAL_COLUMNS = [
    "__TotalRuns", "__BatterRuns", "__Wides", "__NoBalls", "__LegalBall",
    "__Four", "__Six", "__Conceded", "__Dismissal", "__IsWicket",
    "__BowlerWicket", "__BatterBalls",
]


def drop_internal(df):
    return df.drop(columns=[c for c in INTERNAL_COLUMNS if c in df.columns])


# ---------------------------------------------------------------------------
# Grouped tables
# ---------------------------------------------------------------------------

def _existing_dims(df, dimensions):
    return [d for d in dimensions if d and d in df.columns]


_SUMMABLE_COLUMNS = [
    "Balls", "Runs", "Runs Conceded", "4s", "6s", "Wickets", "Boundary Runs",
]


def add_total_row(df, dims):
    """
    Append a Total row: numeric columns are summed, while Strike Rate and
    Economy are recalculated from the overall totals (never summed/averaged).
    """
    if df.empty:
        return df

    total = {}
    for col in _SUMMABLE_COLUMNS:
        if col in df.columns:
            total[col] = df[col].sum()

    balls = total.get("Balls", 0)
    if "Strike Rate" in df.columns:
        runs = total.get("Runs", 0)
        total["Strike Rate"] = round(runs / balls * 100, 2) if balls else pd.NA
    if "Economy" in df.columns:
        conceded = total.get("Runs Conceded", 0)
        total["Economy"] = round(conceded / balls * 6, 2) if balls else pd.NA

    for i, dim in enumerate(dims):
        total[dim] = "Total" if i == 0 else ""

    total_row = pd.DataFrame([total]).reindex(columns=df.columns)
    return pd.concat([df, total_row], ignore_index=True)


def batter_table(df, dimensions, sort_by="Runs", include_boundary_runs=False,
                 include_boundaries=True, include_sr=True):
    """
    Batting-perspective grouping: Balls (legal), Runs (off the bat),
    Strike Rate, 4s, 6s.
    """
    dims = _existing_dims(df, dimensions)
    if not dims or df.empty:
        return pd.DataFrame()

    result = (
        df.groupby(dims, dropna=False)
        .agg(
            Balls=("__LegalBall", "sum"),
            Runs=("__BatterRuns", "sum"),
            **{"4s": ("__Four", "sum"), "6s": ("__Six", "sum")},
        )
        .reset_index()
    )

    if include_sr:
        result["Strike Rate"] = pd.to_numeric(
            result["Runs"] / result["Balls"].replace(0, pd.NA) * 100,
            errors="coerce",
        ).round(2)
    if include_boundary_runs:
        result["Boundary Runs"] = result["4s"] * 4 + result["6s"] * 6
    if not include_boundaries:
        result = result.drop(columns=["4s", "6s"])

    order = [c for c in dims + ["Balls", "Runs", "Strike Rate", "4s", "6s",
                                "Boundary Runs"] if c in result.columns]
    result = result[order]

    if sort_by and sort_by in result.columns:
        result = result.sort_values(sort_by, ascending=False)
    return add_total_row(result.reset_index(drop=True), dims)


def bowler_table(df, dimensions, sort_by="Runs Conceded"):
    """
    Bowling-perspective grouping: Balls (legal), Runs Conceded, Economy,
    4s / 6s conceded, Wickets (bowler-credited).
    """
    dims = _existing_dims(df, dimensions)
    if not dims or df.empty:
        return pd.DataFrame()

    result = (
        df.groupby(dims, dropna=False)
        .agg(
            Balls=("__LegalBall", "sum"),
            **{
                "Runs Conceded": ("__Conceded", "sum"),
                "4s": ("__Four", "sum"),
                "6s": ("__Six", "sum"),
                "Wickets": ("__BowlerWicket", "sum"),
            },
        )
        .reset_index()
    )

    result["Economy"] = pd.to_numeric(
        result["Runs Conceded"] / result["Balls"].replace(0, pd.NA) * 6,
        errors="coerce",
    ).round(2)

    order = dims + ["Balls", "Runs Conceded", "Economy", "4s", "6s", "Wickets"]
    result = result[[c for c in order if c in result.columns]]

    if sort_by and sort_by in result.columns:
        result = result.sort_values(sort_by, ascending=False)
    return add_total_row(result.reset_index(drop=True), dims)


# ---------------------------------------------------------------------------
# Player filtering and summaries
# ---------------------------------------------------------------------------

def player_options(df, column):
    if column not in df.columns:
        return []
    return sorted(df[column].dropna().astype(str).str.strip().unique().tolist())


def filter_player(df, column, player):
    return df[
        df[column].astype(str).str.strip().str.casefold()
        == str(player).strip().casefold()
    ].copy()


def batter_summary(batter_df, batter_name):
    balls = int(batter_df["__LegalBall"].sum())
    runs = int(batter_df["__BatterRuns"].sum())
    fours = int(batter_df["__Four"].sum())
    sixes = int(batter_df["__Six"].sum())
    strike_rate = round(runs / balls * 100, 2) if balls else 0.0

    summary = pd.DataFrame(
        [
            ["Batter", batter_name],
            ["Balls", balls],
            ["Runs", runs],
            ["Strike Rate", strike_rate],
            ["4s", fours],
            ["6s", sixes],
            ["Boundary Runs", fours * 4 + sixes * 6],
        ],
        columns=["Metric", "Value"],
    )
    # Mixed str/int values are not Arrow-serializable; display as text.
    summary["Value"] = summary["Value"].astype(str)
    return summary


def bowler_summary(bowler_df, bowler_name):
    balls = int(bowler_df["__LegalBall"].sum())
    conceded = int(bowler_df["__Conceded"].sum())
    wickets = int(bowler_df["__BowlerWicket"].sum())
    fours = int(bowler_df["__Four"].sum())
    sixes = int(bowler_df["__Six"].sum())

    economy = round(conceded / balls * 6, 2) if balls else 0.0
    bowling_sr = round(balls / wickets, 2) if wickets else "N/A"

    summary = pd.DataFrame(
        [
            ["Bowler", bowler_name],
            ["Balls", balls],
            ["Runs Conceded", conceded],
            ["Wickets", wickets],
            ["Economy", economy],
            ["Bowling Strike Rate", bowling_sr],
            ["4s Conceded", fours],
            ["6s Conceded", sixes],
        ],
        columns=["Metric", "Value"],
    )
    # Mixed str/int values are not Arrow-serializable; display as text.
    summary["Value"] = summary["Value"].astype(str)
    return summary


def wicket_analysis(bowler_df, cols):
    """
    One row per dismissal on the selected bowler's deliveries:
    Batter, Dismissal, Wicket (credited to bowler or not).
    Returns an empty dataframe when no wicket data exists.
    """
    if "__Dismissal" not in bowler_df.columns:
        return pd.DataFrame()

    wickets = bowler_df[bowler_df["__IsWicket"] == 1]
    if wickets.empty:
        return pd.DataFrame()

    player_out_col = cols.get("player_out")
    if player_out_col and player_out_col in wickets.columns:
        batter = wickets[player_out_col].astype(str)
    elif "Striker" in wickets.columns:
        batter = wickets["Striker"].astype(str)
    else:
        batter = pd.Series("Unknown", index=wickets.index)

    return pd.DataFrame(
        {
            "Batter": batter,
            "Dismissal": wickets["__Dismissal"],
            "Wicket": wickets["__BowlerWicket"].map(
                {1: "Bowler Wicket", 0: "Not Credited to Bowler"}
            ),
        }
    ).reset_index(drop=True)


def has_wicket_data(df):
    return "__Dismissal" in df.columns and (df["__IsWicket"] == 1).any()


# ---------------------------------------------------------------------------
# Excel export
# ---------------------------------------------------------------------------

def build_excel(tables):
    """
    Build an Excel workbook from {sheet_name: dataframe}. Empty / None tables
    are skipped. Returns workbook bytes.
    """
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet, table in tables.items():
            if table is None or table.empty:
                continue
            table.to_excel(writer, sheet_name=str(sheet)[:31], index=False)
    buffer.seek(0)
    return buffer.getvalue()
