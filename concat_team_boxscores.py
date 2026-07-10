"""Concatenate weekly team boxscore CSVs into one file with game dates and scores."""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before nfl_data_py (HTTPS downloads)

from pathlib import Path

import nfl_data_py as nfl
import pandas as pd

SEASON = 2025
WEEKLY_FILE_PATTERN = "week_*_team_boxscore.csv"


def load_weekly_boxscore_files(season: int) -> pd.DataFrame:
    """Read and stack all weekly team CSV files for a season."""
    team_dir = Path("archive") / str(season) / "team"
    week_files = sorted(team_dir.glob(WEEKLY_FILE_PATTERN))

    if not week_files:
        raise FileNotFoundError(
            f"No weekly files found in {team_dir.resolve()}. "
            f"Run build_team_boxscores.py first."
        )

    frames = [pd.read_csv(path) for path in week_files]
    combined = pd.concat(frames, ignore_index=True)
    return combined.drop_duplicates().reset_index(drop=True)


def _schedule_team_view(schedule: pd.DataFrame, side: str) -> pd.DataFrame:
    """Reshape schedule rows into one row per team with scores and betting lines."""
    if side == "home":
        team_col, opp_col = "home_team", "away_team"
        home_away = "Home"
        score_team, score_opp = "home_score", "away_score"
        spread_sign = -1
    else:
        team_col, opp_col = "away_team", "home_team"
        home_away = "Away"
        score_team, score_opp = "away_score", "home_score"
        spread_sign = 1

    view = schedule.copy()
    view["team"] = view[team_col]
    view["opponent"] = view[opp_col]
    view["home_away"] = home_away
    view["team_score"] = view[score_team]
    view["opponent_score"] = view[score_opp]
    view["team_spread"] = view["spread_line"] * spread_sign
    return view


def add_game_context(boxscores: pd.DataFrame, season: int) -> pd.DataFrame:
    """Attach gameday, scores, and betting context from the nflverse schedule."""
    schedule = nfl.import_schedules([season])
    schedule_cols = [
        "season",
        "week",
        "season_type",
        "gameday",
        "weekday",
        "gametime",
        "team",
        "opponent",
        "home_away",
        "team_score",
        "opponent_score",
        "team_spread",
        "total_line",
        "div_game",
        "location",
        "stadium",
        "roof",
        "surface",
    ]

    schedule["season_type"] = schedule["game_type"]
    team_games = pd.concat(
        [_schedule_team_view(schedule, "home"), _schedule_team_view(schedule, "away")],
        ignore_index=True,
    )
    team_games = team_games[schedule_cols].drop_duplicates()

    merged = boxscores.merge(
        team_games,
        on=["season", "week", "season_type", "team", "opponent"],
        how="left",
    )
    merged["gameday"] = pd.to_datetime(merged["gameday"])
    merged["total_points"] = merged["team_score"] + merged["opponent_score"]

    has_result = merged["total_points"].notna() & merged["total_line"].notna()
    over = has_result & (merged["total_points"] > merged["total_line"])
    under = has_result & (merged["total_points"] < merged["total_line"])
    push = has_result & (merged["total_points"] == merged["total_line"])

    merged["over_under"] = pd.NA
    merged.loc[over, "over_under"] = "Over"
    merged.loc[under, "over_under"] = "Under"
    merged.loc[push, "over_under"] = "Push"

    has_scores = merged["team_score"].notna() & merged["opponent_score"].notna()
    win = has_scores & (merged["team_score"] > merged["opponent_score"])
    loss = has_scores & (merged["team_score"] < merged["opponent_score"])
    tie = has_scores & (merged["team_score"] == merged["opponent_score"])

    merged["result"] = pd.NA
    merged.loc[win, "result"] = "W"
    merged.loc[loss, "result"] = "L"
    merged.loc[tie, "result"] = "T"

    id_cols = [
        "gameday",
        "weekday",
        "gametime",
        "season",
        "week",
        "season_type",
        "team",
        "opponent",
        "home_away",
        "result",
        "team_score",
        "opponent_score",
        "total_points",
        "team_spread",
        "total_line",
        "over_under",
        "div_game",
        "location",
        "stadium",
        "roof",
        "surface",
        "game_id",
    ]
    stat_cols = [col for col in merged.columns if col not in id_cols]
    return merged[id_cols + stat_cols]


def concat_team_boxscores(season: int) -> pd.DataFrame:
    """Build one combined team boxscore dataframe for the season."""
    combined = load_weekly_boxscore_files(season)
    combined = add_game_context(combined, season)

    sort_cols = ["gameday", "team"]
    return combined.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def main() -> None:
    print(f"Concatenating {SEASON} team weekly boxscores...\n")

    combined = concat_team_boxscores(SEASON)

    output_dir = Path("archive") / str(SEASON) / "team"
    output_file = output_dir / f"{SEASON}_team_combined.csv"
    combined.to_csv(output_file, index=False, encoding="utf-8-sig")

    weeks = combined["week"].nunique()
    teams = combined["team"].nunique()
    print(f"  {len(combined):,} rows from {weeks} weeks")
    print(f"  {teams} teams")
    print(f"  date range: {combined['gameday'].min().date()} to {combined['gameday'].max().date()}\n")
    print(f"Saved combined file:\n  {output_file.resolve()}")
    print("\nSort in Excel by gameday, then filter by team for weekly team stats.")


if __name__ == "__main__":
    main()
