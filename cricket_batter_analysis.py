"""
Fully Automated Cricket Batter Analysis
---------------------------------------
Usage:
    python cricket_batter_analysis.py input.csv --batter "Tim Seifert"

The script:
1. Detects likely cricket columns automatically.
2. Filters one batter.
3. Produces Excel sheets for:
   - Ball-by-ball filtered data
   - Summary
   - Bowler analysis
   - Bowler + Shot Type
   - Bowler + Shot Connection
   - Shot Type
   - Shot Connection
   - Pitching Length
   - Pitching Line
   - Bowling Type
   - Bowling Hand
   - False Shot
   - Feet Movement
   - Delivery Type
   - Boundaries
   - Exported CSV files for every analysis table
"""

import argparse
import re
from pathlib import Path
import pandas as pd

# Shared helpers now live in analysis_engine so the Streamlit app (app.py)
# and this CLI script use the same logic.
from analysis_engine import find_col, numeric, group_analysis


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input_csv", help="Input CSV file")
    parser.add_argument("--batter", required=True, help="Batter/striker name")
    parser.add_argument(
        "--output",
        default=None,
        help="Output Excel filename. Default: <batter>_Cricket_Analysis.xlsx",
    )
    args = parser.parse_args()

    input_path = Path(args.input_csv)
    if not input_path.exists():
        raise FileNotFoundError(f"File not found: {input_path}")

    df = pd.read_csv(input_path, low_memory=False)

    # -------- Column detection --------
    striker_col = find_col(
        df,
        ["Striker", "Batter", "Batsman", "Batter Name", "Striker Name"],
        required=True,
    )
    bowler_col = find_col(
        df,
        ["Bowler", "Bowler Name"],
        required=False,
    )

    batter_runs_col = find_col(
        df,
        ["Batter Runs", "Batter Run", "Runs Batter", "Batsman Runs"],
        required=False,
    )
    runs_col = find_col(
        df,
        ["Runs", "Total Runs", "Team Runs", "Runs Off Bat"],
        required=False,
    )
    batter_balls_col = find_col(
        df,
        ["Batter Ball", "Batter Balls", "Ball Faced", "Balls Faced"],
        required=False,
    )

    shot_type_col = find_col(
        df,
        ["Shot Type", "Shot", "Batter Shot Type"],
        required=False,
    )
    shot_connection_col = find_col(
        df,
        ["Shot Connection", "Connection", "Contact", "Contact Quality"],
        required=False,
    )
    false_shot_col = find_col(
        df,
        ["False Shot", "FalseShot"],
        required=False,
    )
    feet_col = find_col(
        df,
        ["Feet Movement", "Foot Movement", "Feet"],
        required=False,
    )
    length_col = find_col(
        df,
        ["Pitching Length", "Length", "Pitch Length"],
        required=False,
    )
    line_col = find_col(
        df,
        ["Pitching Line", "Line", "Pitch Line"],
        required=False,
    )
    delivery_col = find_col(
        df,
        ["Delivery Type", "Ball Type", "Delivery"],
        required=False,
    )
    bowling_type_col = find_col(
        df,
        ["Bowling Type", "Bowler Type"],
        required=False,
    )
    bowling_hand_col = find_col(
        df,
        ["Bowling Hand", "Bowler Hand"],
        required=False,
    )
    wides_col = find_col(df, ["Wides", "Wide"], required=False)
    noballs_col = find_col(df, ["No Balls", "No Ball", "Noballs"], required=False)
    extras_col = find_col(df, ["Extras", "Extra Runs"], required=False)

    # -------- Filter batter --------
    target = args.batter.strip().casefold()
    batter_df = df[
        df[striker_col].astype(str).str.strip().str.casefold() == target
    ].copy()

    if batter_df.empty:
        available = sorted(
            df[striker_col].dropna().astype(str).str.strip().unique().tolist()
        )
        raise ValueError(
            f'Batter "{args.batter}" not found.\n'
            f"Available batters include: {available[:100]}"
        )

    # -------- Standard internal columns --------
    if batter_runs_col:
        batter_df["__BatterRuns"] = numeric(batter_df, batter_runs_col)
    elif runs_col:
        batter_df["__BatterRuns"] = numeric(batter_df, runs_col)
    else:
        batter_df["__BatterRuns"] = 0

    # If a dedicated ball-faced column exists, use it; otherwise each legal/non-null
    # delivery is treated as one ball, then wides/no-balls are removed when available.
    if batter_balls_col:
        batter_df["__BatterBalls"] = numeric(batter_df, batter_balls_col)
    else:
        batter_df["__BatterBalls"] = 1.0
        if wides_col:
            batter_df = batter_df[numeric(batter_df, wides_col) == 0]
        if noballs_col:
            batter_df = batter_df[numeric(batter_df, noballs_col) == 0]

    # Boundaries based on batter runs, not total team runs.
    batter_df["__Four"] = (batter_df["__BatterRuns"] == 4).astype(int)
    batter_df["__Six"] = (batter_df["__BatterRuns"] == 6).astype(int)

    # -------- Rename selected analysis fields to stable names --------
    rename_map = {}
    for original, stable in [
        (striker_col, "Striker"),
        (bowler_col, "Bowler"),
        (shot_type_col, "Shot Type"),
        (shot_connection_col, "Shot Connection"),
        (false_shot_col, "False Shot"),
        (feet_col, "Feet Movement"),
        (length_col, "Pitching Length"),
        (line_col, "Pitching Line"),
        (delivery_col, "Delivery Type"),
        (bowling_type_col, "Bowling Type"),
        (bowling_hand_col, "Bowling Hand"),
    ]:
        if original:
            rename_map[original] = stable

    batter_df = batter_df.rename(columns=rename_map)

    # -------- Summary --------
    total_balls = batter_df["__BatterBalls"].count()
    total_runs = batter_df["__BatterRuns"].sum()
    fours = batter_df["__Four"].sum()
    sixes = batter_df["__Six"].sum()

    summary = pd.DataFrame(
        [
            ["Batter", args.batter],
            ["Balls", total_balls],
            ["Runs", total_runs],
            ["Strike Rate", round(total_runs / total_balls * 100, 2) if total_balls else 0],
            ["4s", fours],
            ["6s", sixes],
            ["Boundary Runs", fours * 4 + sixes * 6],
            ["Boundary %", round((fours * 4 + sixes * 6) / total_runs * 100, 2) if total_runs else 0],
            ["Unique Bowlers", batter_df["Bowler"].nunique() if "Bowler" in batter_df else 0],
        ],
        columns=["Metric", "Value"],
    )

    # -------- Analysis tables --------
    analyses = {
        "Bowler Analysis": group_analysis(batter_df, ["Bowler"]),
        "Bowler Shot Type": group_analysis(batter_df, ["Bowler", "Shot Type"]),
        "Bowler Connection": group_analysis(batter_df, ["Bowler", "Shot Connection"]),
        "Shot Type": group_analysis(batter_df, ["Shot Type"]),
        "Shot Connection": group_analysis(batter_df, ["Shot Connection"]),
        "Pitching Length": group_analysis(batter_df, ["Pitching Length"]),
        "Pitching Line": group_analysis(batter_df, ["Pitching Line"]),
        "Bowling Type": group_analysis(batter_df, ["Bowling Type"]),
        "Bowling Hand": group_analysis(batter_df, ["Bowling Hand"]),
        "False Shot": group_analysis(batter_df, ["False Shot"]),
        "Feet Movement": group_analysis(batter_df, ["Feet Movement"]),
        "Delivery Type": group_analysis(batter_df, ["Delivery Type"]),
        "Bowler Length": group_analysis(batter_df, ["Bowler", "Pitching Length"]),
        "Bowler Line": group_analysis(batter_df, ["Bowler", "Pitching Line"]),
        "Bowler Type": group_analysis(batter_df, ["Bowler", "Bowling Type"]),
    }

    # Remove empty tables
    analyses = {k: v for k, v in analyses.items() if not v.empty}

    # -------- Top/best/worst insights --------
    insights = []

    if "Bowler Analysis" in analyses:
        ba = analyses["Bowler Analysis"].copy()
        if not ba.empty:
            top_runs = ba.sort_values("Runs", ascending=False).iloc[0]
            insights.append(["Most Runs vs Bowler", top_runs["Bowler"], top_runs["Runs"]])
            best_sr = ba.sort_values("Strike Rate", ascending=False).iloc[0]
            insights.append(["Highest SR vs Bowler", best_sr["Bowler"], best_sr["Strike Rate"]])

    if "Shot Type" in analyses:
        st = analyses["Shot Type"].sort_values("Runs", ascending=False).iloc[0]
        insights.append(["Highest-Scoring Shot Type", st["Shot Type"], st["Runs"]])

    if "Shot Connection" in analyses:
        sc = analyses["Shot Connection"].sort_values("Runs", ascending=False).iloc[0]
        insights.append(["Highest-Scoring Connection", sc["Shot Connection"], sc["Runs"]])

    insights_df = pd.DataFrame(insights, columns=["Insight", "Category", "Value"])

    # -------- Clean ball-by-ball output --------
    internal_cols = [
        "__BatterRuns",
        "__BatterBalls",
        "__Four",
        "__Six",
    ]
    ball_by_ball = batter_df.drop(columns=[c for c in internal_cols if c in batter_df.columns]).copy()

    # -------- Output --------
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", args.batter.strip())
    output_path = (
        Path(args.output)
        if args.output
        else input_path.with_name(f"{safe_name}_Cricket_Analysis.xlsx")
    )

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="Summary", index=False)
        insights_df.to_excel(writer, sheet_name="Key Insights", index=False)
        ball_by_ball.to_excel(writer, sheet_name="Ball By Ball", index=False)

        for sheet, table in analyses.items():
            table.to_excel(writer, sheet_name=sheet[:31], index=False)

    # -------- Also export each analysis as CSV --------
    csv_dir = output_path.with_name(output_path.stem + "_CSVs")
    csv_dir.mkdir(exist_ok=True)

    summary.to_csv(csv_dir / "Summary.csv", index=False)
    insights_df.to_csv(csv_dir / "Key_Insights.csv", index=False)
    ball_by_ball.to_csv(csv_dir / "Ball_By_Ball.csv", index=False)

    for sheet, table in analyses.items():
        filename = re.sub(r"[^A-Za-z0-9_-]+", "_", sheet) + ".csv"
        table.to_csv(csv_dir / filename, index=False)

    print("=" * 70)
    print("CRICKET BATTER ANALYSIS COMPLETED")
    print("=" * 70)
    print(f"Batter       : {args.batter}")
    print(f"Balls        : {int(total_balls)}")
    print(f"Runs         : {int(total_runs)}")
    print(f"Strike Rate  : {total_runs / total_balls * 100:.2f}" if total_balls else "Strike Rate  : 0.00")
    print(f"4s           : {int(fours)}")
    print(f"6s           : {int(sixes)}")
    print(f"Excel report : {output_path}")
    print(f"CSV folder   : {csv_dir}")
    print("=" * 70)


if __name__ == "__main__":
    main()
