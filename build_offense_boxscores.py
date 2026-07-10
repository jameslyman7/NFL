"""Build weekly offensive player boxscores for a season and export to CSV for Excel."""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before pandas (HTTPS downloads)

import subprocess
import sys
from pathlib import Path

import pandas as pd

SEASON = 2025
STATS_PLAYER_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/stats_player/"
    "stats_player_week_{season}.parquet"
)

OFFENSE_POSITION_GROUPS = ("QB", "RB", "WR", "TE", "OL", "FB")

# nflverse stats_player weekly columns → Excel-friendly boxscore layout
BOXSCORE_COLUMNS = {
    "season": "season",
    "week": "week",
    "season_type": "season_type",
    "team": "team",
    "opponent_team": "opponent",
    "player_id": "player_id",
    "player_name": "player_name",
    "player_display_name": "player_display_name",
    "position": "position",
    "position_group": "position_group",
    "completions": "pass_cmp",
    "attempts": "pass_att",
    "passing_yards": "pass_yds",
    "passing_tds": "pass_td",
    "passing_interceptions": "pass_int",
    "sacks_suffered": "pass_sacks",
    "sack_yards_lost": "pass_sack_yds",
    "passing_first_downs": "pass_fd",
    "passing_2pt_conversions": "pass_2pt",
    "carries": "rush_att",
    "rushing_yards": "rush_yds",
    "rushing_tds": "rush_td",
    "rushing_fumbles": "rush_fum",
    "rushing_fumbles_lost": "rush_fum_lost",
    "rushing_first_downs": "rush_fd",
    "rushing_2pt_conversions": "rush_2pt",
    "receptions": "rec",
    "targets": "targets",
    "receiving_yards": "rec_yds",
    "receiving_tds": "rec_td",
    "receiving_fumbles": "rec_fum",
    "receiving_fumbles_lost": "rec_fum_lost",
    "receiving_first_downs": "rec_fd",
    "receiving_2pt_conversions": "rec_2pt",
}

COUNTING_STAT_COLUMNS = [
    "pass_cmp",
    "pass_att",
    "pass_yds",
    "pass_td",
    "pass_int",
    "pass_sacks",
    "pass_sack_yds",
    "pass_fd",
    "pass_2pt",
    "rush_att",
    "rush_yds",
    "rush_td",
    "rush_fum",
    "rush_fum_lost",
    "rush_fd",
    "rush_2pt",
    "rec",
    "targets",
    "rec_yds",
    "rec_td",
    "rec_fum",
    "rec_fum_lost",
    "rec_fd",
    "rec_2pt",
]


def load_offense_weekly_boxscores(season: int) -> pd.DataFrame:
    """Load nflverse weekly player stats and shape them into an offensive boxscore dataframe."""
    url = STATS_PLAYER_URL.format(season=season)
    source_columns = list(BOXSCORE_COLUMNS.keys())
    weekly = pd.read_parquet(url, columns=source_columns, engine="auto")

    offense = weekly[weekly["position_group"].isin(OFFENSE_POSITION_GROUPS)].copy()
    boxscores = offense.rename(columns=BOXSCORE_COLUMNS)
    boxscores[COUNTING_STAT_COLUMNS] = boxscores[COUNTING_STAT_COLUMNS].fillna(0)

    sort_cols = ["week", "season_type", "team", "position_group", "player_display_name"]
    return boxscores.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def export_boxscores(boxscores: pd.DataFrame, season: int) -> Path:
    """Write season archive CSV and one CSV per week."""
    archive_dir = Path("archive") / str(season) / "offense"
    archive_dir.mkdir(parents=True, exist_ok=True)

    season_file = archive_dir / f"{season}_offense_weekly_boxscores.csv"
    boxscores.to_csv(season_file, index=False, encoding="utf-8-sig")

    for week, week_df in boxscores.groupby("week", sort=True):
        week_file = archive_dir / f"week_{int(week):02d}_offense_boxscore.csv"
        week_df.to_csv(week_file, index=False, encoding="utf-8-sig")

    return season_file


def main() -> None:
    print(f"Building {SEASON} offensive weekly boxscores...\n")

    boxscores = load_offense_weekly_boxscores(SEASON)

    weeks = sorted(boxscores["week"].unique())
    players = boxscores["player_id"].nunique()
    print(f"  {len(boxscores):,} player-week rows")
    print(f"  {players:,} unique offensive players")
    print(f"  weeks {weeks[0]}–{weeks[-1]} ({boxscores['season_type'].nunique()} season types)\n")

    output_file = export_boxscores(boxscores, SEASON)
    print(f"Saved season file:\n  {output_file.resolve()}")
    print(f"Saved weekly files in:\n  {output_file.parent.resolve()}")

    print("\nRunning concat_offense_boxscores.py...")
    subprocess.run([sys.executable, "concat_offense_boxscores.py"], check=True)


if __name__ == "__main__":
    main()
