"""Build weekly defensive player boxscores for a season and export to CSV for Excel."""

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

DEFENSE_POSITION_GROUPS = ("DB", "DL", "LB")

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
    "def_tackles_solo": "tackles_solo",
    "def_tackle_assists": "tackle_assists",
    "def_tackles_with_assist": "tackles_with_assist",
    "def_tackles_for_loss": "tfl",
    "def_tackles_for_loss_yards": "tfl_yds",
    "def_fumbles_forced": "fumbles_forced",
    "def_sacks": "sacks",
    "def_sack_yards": "sack_yds",
    "def_qb_hits": "qb_hits",
    "def_interceptions": "interceptions",
    "def_interception_yards": "int_yds",
    "def_pass_defended": "pass_defended",
    "def_tds": "def_td",
    "def_fumbles": "def_fumbles",
    "def_safeties": "safeties",
    "fumble_recovery_own": "fum_rec_own",
    "fumble_recovery_yards_own": "fum_rec_yds_own",
    "fumble_recovery_opp": "fum_rec_opp",
    "fumble_recovery_yards_opp": "fum_rec_yds_opp",
    "fumble_recovery_tds": "fum_rec_td",
}

COUNTING_STAT_COLUMNS = [
    "tackles_solo",
    "tackle_assists",
    "tackles_with_assist",
    "tfl",
    "tfl_yds",
    "fumbles_forced",
    "sacks",
    "sack_yds",
    "qb_hits",
    "interceptions",
    "int_yds",
    "pass_defended",
    "def_td",
    "def_fumbles",
    "safeties",
    "fum_rec_own",
    "fum_rec_yds_own",
    "fum_rec_opp",
    "fum_rec_yds_opp",
    "fum_rec_td",
]


def load_defense_weekly_boxscores(season: int) -> pd.DataFrame:
    """Load nflverse weekly player stats and shape them into a defensive boxscore dataframe."""
    url = STATS_PLAYER_URL.format(season=season)
    source_columns = list(BOXSCORE_COLUMNS.keys())
    weekly = pd.read_parquet(url, columns=source_columns, engine="auto")

    defense = weekly[weekly["position_group"].isin(DEFENSE_POSITION_GROUPS)].copy()
    boxscores = defense.rename(columns=BOXSCORE_COLUMNS)
    boxscores[COUNTING_STAT_COLUMNS] = boxscores[COUNTING_STAT_COLUMNS].fillna(0)
    boxscores["tackles_total"] = boxscores["tackles_solo"] + boxscores["tackle_assists"]

    sort_cols = ["week", "season_type", "team", "position_group", "player_display_name"]
    return boxscores.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def export_boxscores(boxscores: pd.DataFrame, season: int) -> Path:
    """Write season archive CSV and one CSV per week."""
    archive_dir = Path("archive") / str(season) / "defense"
    archive_dir.mkdir(parents=True, exist_ok=True)

    season_file = archive_dir / f"{season}_defense_weekly_boxscores.csv"
    boxscores.to_csv(season_file, index=False, encoding="utf-8-sig")

    for week, week_df in boxscores.groupby("week", sort=True):
        week_file = archive_dir / f"week_{int(week):02d}_defense_boxscore.csv"
        week_df.to_csv(week_file, index=False, encoding="utf-8-sig")

    return season_file


def main() -> None:
    print(f"Building {SEASON} defensive weekly boxscores...\n")

    boxscores = load_defense_weekly_boxscores(SEASON)

    weeks = sorted(boxscores["week"].unique())
    players = boxscores["player_id"].nunique()
    print(f"  {len(boxscores):,} player-week rows")
    print(f"  {players:,} unique defensive players")
    print(f"  weeks {weeks[0]}–{weeks[-1]} ({boxscores['season_type'].nunique()} season types)\n")

    output_file = export_boxscores(boxscores, SEASON)
    print(f"Saved season file:\n  {output_file.resolve()}")
    print(f"Saved weekly files in:\n  {output_file.parent.resolve()}")

    print("\nRunning concat_defense_boxscores.py...")
    subprocess.run([sys.executable, "concat_defense_boxscores.py"], check=True)


if __name__ == "__main__":
    main()
