"""Concatenate weekly team boxscore CSVs into one file with game dates and scores."""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before nfl_data_py (HTTPS downloads)

from pathlib import Path

import nfl_data_py as nfl
import nflverse_schedules
import pandas as pd

from build_team_boxscores import SEASON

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
    schedule = nflverse_schedules.import_schedules([season])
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


RATING_WINDOW = 4


def add_team_ratings(boxscores: pd.DataFrame) -> pd.DataFrame:
    """Add rolling offensive/defensive ranks and a power rating over the last N games.

    For each team-game row, only that team's most recent completed games are used
    (up to RATING_WINDOW, fewer early in the season). Future results never leak into
    earlier weeks. Ranks are computed within each (season_type, week) snapshot:
    1 = best offense (most points/game), 1 = best defense (fewest points allowed/game).
    power_rating is the team's average scoring margin over that same window.
    """
    df = boxscores.sort_values(["gameday", "gametime", "team"], kind="stable").copy()

    played = df["team_score"].notna() & df["opponent_score"].notna()
    df["_scored"] = df["team_score"].where(played)
    df["_allowed"] = df["opponent_score"].where(played)
    df["_played"] = played.astype(float)

    by_team = df.groupby("team", sort=False)
    window = by_team.rolling(RATING_WINDOW, min_periods=1)
    df["_games"] = window["_played"].sum().reset_index(level=0, drop=True)
    df["_window_scored"] = window["_scored"].sum().reset_index(level=0, drop=True)
    df["_window_allowed"] = window["_allowed"].sum().reset_index(level=0, drop=True)

    games = df["_games"].where(df["_games"] > 0)
    df["_pts_scored_pg"] = df["_window_scored"] / games
    df["_pts_allowed_pg"] = df["_window_allowed"] / games

    df["power_rating"] = (df["_pts_scored_pg"] - df["_pts_allowed_pg"]).round(2)

    by_week = df.groupby(["season_type", "week"])
    df["offensive_rank"] = (
        by_week["_pts_scored_pg"].rank(ascending=False, method="min").astype("Int64")
    )
    df["defensive_rank"] = (
        by_week["_pts_allowed_pg"].rank(ascending=True, method="min").astype("Int64")
    )

    df = df.drop(
        columns=[
            "_scored",
            "_allowed",
            "_played",
            "_games",
            "_window_scored",
            "_window_allowed",
            "_pts_scored_pg",
            "_pts_allowed_pg",
        ]
    )

    rating_cols = ["offensive_rank", "defensive_rank", "power_rating"]
    other_cols = [c for c in df.columns if c not in rating_cols]
    anchor = other_cols.index("over_under") + 1
    ordered = other_cols[:anchor] + rating_cols + other_cols[anchor:]
    return df[ordered]


def concat_team_boxscores(season: int) -> pd.DataFrame:
    """Build one combined team boxscore dataframe for the season."""
    combined = load_weekly_boxscore_files(season)
    combined = add_game_context(combined, season)
    combined = add_team_ratings(combined)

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
