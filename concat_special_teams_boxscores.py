"""Concatenate weekly special teams boxscore CSVs into one file with game dates."""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before nfl_data_py (HTTPS downloads)

import subprocess
import sys
from pathlib import Path

import nfl_data_py as nfl
import pandas as pd

from build_special_teams_boxscores import SEASON

WEEKLY_FILE_PATTERN = "week_*_special_teams_boxscore.csv"


def load_weekly_boxscore_files(season: int) -> pd.DataFrame:
    """Read and stack all weekly special teams CSV files for a season."""
    st_dir = Path("archive") / str(season) / "special_teams"
    week_files = sorted(st_dir.glob(WEEKLY_FILE_PATTERN))

    if not week_files:
        raise FileNotFoundError(
            f"No weekly files found in {st_dir.resolve()}. "
            f"Run build_special_teams_boxscores.py first."
        )

    frames = [pd.read_csv(path) for path in week_files]
    combined = pd.concat(frames, ignore_index=True)
    return combined.drop_duplicates().reset_index(drop=True)


def add_game_dates(boxscores: pd.DataFrame, season: int) -> pd.DataFrame:
    """Attach gameday/gametime from the nflverse schedule for date sorting."""
    schedule = nfl.import_schedules([season])
    game_dates = schedule[
        ["season", "week", "gameday", "weekday", "gametime", "home_team", "away_team"]
    ]

    home_games = game_dates.rename(columns={"home_team": "team"})
    away_games = game_dates.rename(columns={"away_team": "team"})
    team_games = pd.concat([home_games, away_games], ignore_index=True)
    team_games = team_games[["season", "week", "team", "gameday", "weekday", "gametime"]].drop_duplicates()

    merged = boxscores.merge(team_games, on=["season", "week", "team"], how="left")
    merged["gameday"] = pd.to_datetime(merged["gameday"])

    id_cols = [
        "gameday",
        "weekday",
        "gametime",
        "season",
        "week",
        "season_type",
        "team",
        "opponent",
        "player_id",
        "player_name",
        "player_display_name",
        "position",
        "position_group",
    ]
    stat_cols = [col for col in merged.columns if col not in id_cols]
    return merged[id_cols + stat_cols]


def concat_special_teams_boxscores(season: int) -> pd.DataFrame:
    """Build one combined special teams boxscore dataframe for the season."""
    combined = load_weekly_boxscore_files(season)
    combined = add_game_dates(combined, season)

    sort_cols = ["gameday", "team", "player_display_name"]
    return combined.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def main() -> None:
    print(f"Concatenating {SEASON} special teams weekly boxscores...\n")

    combined = concat_special_teams_boxscores(SEASON)

    output_dir = Path("archive") / str(SEASON) / "special_teams"
    output_file = output_dir / f"{SEASON}_special_teams_combined.csv"
    combined.to_csv(output_file, index=False, encoding="utf-8-sig")

    weeks = combined["week"].nunique()
    players = combined["player_id"].nunique()
    print(f"  {len(combined):,} rows from {weeks} weeks")
    print(f"  {players:,} unique players")
    print(f"  date range: {combined['gameday'].min().date()} to {combined['gameday'].max().date()}\n")
    print(f"Saved combined file:\n  {output_file.resolve()}")
    print("\nSort in Excel by gameday, then group/filter by player_display_name and team.")

    print("\nRunning build_team_boxscores.py...")
    subprocess.run([sys.executable, "build_team_boxscores.py"], check=True)


if __name__ == "__main__":
    main()
