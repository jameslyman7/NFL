"""Build weekly team boxscores for a season and export to CSV for Excel."""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before pandas (HTTPS downloads)

import subprocess
import sys
from pathlib import Path

import pandas as pd

SEASON = 2025
STATS_TEAM_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/stats_team/"
    "stats_team_week_{season}.parquet"
)

BOXSCORE_COLUMNS = {
    "season": "season",
    "week": "week",
    "season_type": "season_type",
    "team": "team",
    "opponent_team": "opponent",
    "game_id": "game_id",
    "completions": "pass_cmp",
    "attempts": "pass_att",
    "passing_yards": "pass_yds",
    "passing_tds": "pass_td",
    "passing_interceptions": "pass_int",
    "sacks_suffered": "pass_sacks",
    "sack_yards_lost": "pass_sack_yds",
    "sack_fumbles": "pass_sack_fum",
    "sack_fumbles_lost": "pass_sack_fum_lost",
    "passing_air_yards": "pass_air_yds",
    "passing_yards_after_catch": "pass_yac",
    "passing_first_downs": "pass_fd",
    "passing_epa": "pass_epa",
    "passing_cpoe": "pass_cpoe",
    "passing_2pt_conversions": "pass_2pt",
    "carries": "rush_att",
    "rushing_yards": "rush_yds",
    "rushing_tds": "rush_td",
    "rushing_fumbles": "rush_fum",
    "rushing_fumbles_lost": "rush_fum_lost",
    "rushing_first_downs": "rush_fd",
    "rushing_epa": "rush_epa",
    "rushing_2pt_conversions": "rush_2pt",
    "receptions": "rec",
    "targets": "targets",
    "receiving_yards": "rec_yds",
    "receiving_tds": "rec_td",
    "receiving_fumbles": "rec_fum",
    "receiving_fumbles_lost": "rec_fum_lost",
    "receiving_air_yards": "rec_air_yds",
    "receiving_yards_after_catch": "rec_yac",
    "receiving_first_downs": "rec_fd",
    "receiving_epa": "rec_epa",
    "receiving_2pt_conversions": "rec_2pt",
    "special_teams_tds": "st_td",
    "def_tackles_solo": "tkl_solo",
    "def_tackle_assists": "tkl_ast",
    "def_tackles_with_assist": "tkl_with_ast",
    "def_tackles_for_loss": "tfl",
    "def_tackles_for_loss_yards": "tfl_yds",
    "def_fumbles_forced": "fum_forced",
    "def_sacks": "sacks",
    "def_sack_yards": "sack_yds",
    "def_qb_hits": "qb_hits",
    "def_interceptions": "interceptions",
    "def_interception_yards": "int_yds",
    "def_pass_defended": "pass_defended",
    "def_tds": "def_td",
    "def_fumbles": "def_fum",
    "def_safeties": "safeties",
    "misc_yards": "misc_yds",
    "fumble_recovery_own": "fum_rec_own",
    "fumble_recovery_yards_own": "fum_rec_yds_own",
    "fumble_recovery_opp": "fum_rec_opp",
    "fumble_recovery_yards_opp": "fum_rec_yds_opp",
    "fumble_recovery_tds": "fum_rec_td",
    "penalties": "penalties",
    "penalty_yards": "penalty_yds",
    "timeouts": "timeouts",
    "punt_returns": "punt_ret",
    "punt_return_yards": "punt_ret_yds",
    "kickoff_returns": "ko_ret",
    "kickoff_return_yards": "ko_ret_yds",
    "fg_made": "fg_made",
    "fg_att": "fg_att",
    "fg_missed": "fg_missed",
    "fg_blocked": "fg_blocked",
    "fg_long": "fg_long",
    "fg_pct": "fg_pct",
    "pat_made": "pat_made",
    "pat_att": "pat_att",
    "pat_missed": "pat_missed",
    "pat_blocked": "pat_blocked",
    "pat_pct": "pat_pct",
    "gwfg_made": "gwfg_made",
    "gwfg_att": "gwfg_att",
    "gwfg_missed": "gwfg_missed",
    "gwfg_blocked": "gwfg_blocked",
    "gwfg_distance": "gwfg_distance",
}

COUNTING_STAT_COLUMNS = [
    "pass_cmp",
    "pass_att",
    "pass_yds",
    "pass_td",
    "pass_int",
    "pass_sacks",
    "pass_sack_yds",
    "pass_sack_fum",
    "pass_sack_fum_lost",
    "pass_air_yds",
    "pass_yac",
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
    "rec_air_yds",
    "rec_yac",
    "rec_fd",
    "rec_2pt",
    "st_td",
    "tkl_solo",
    "tkl_ast",
    "tkl_with_ast",
    "tfl",
    "tfl_yds",
    "fum_forced",
    "sacks",
    "sack_yds",
    "qb_hits",
    "interceptions",
    "int_yds",
    "pass_defended",
    "def_td",
    "def_fum",
    "safeties",
    "misc_yds",
    "fum_rec_own",
    "fum_rec_yds_own",
    "fum_rec_opp",
    "fum_rec_yds_opp",
    "fum_rec_td",
    "penalties",
    "penalty_yds",
    "timeouts",
    "punt_ret",
    "punt_ret_yds",
    "ko_ret",
    "ko_ret_yds",
    "fg_made",
    "fg_att",
    "fg_missed",
    "fg_blocked",
    "pat_made",
    "pat_att",
    "pat_missed",
    "pat_blocked",
    "gwfg_made",
    "gwfg_att",
    "gwfg_missed",
    "gwfg_blocked",
]


def load_team_weekly_boxscores(season: int) -> pd.DataFrame:
    """Load nflverse weekly team stats into an Excel-friendly boxscore dataframe."""
    url = STATS_TEAM_URL.format(season=season)
    source_columns = list(BOXSCORE_COLUMNS.keys())
    weekly = pd.read_parquet(url, columns=source_columns, engine="auto")

    boxscores = weekly.rename(columns=BOXSCORE_COLUMNS)
    boxscores[COUNTING_STAT_COLUMNS] = boxscores[COUNTING_STAT_COLUMNS].fillna(0)
    boxscores["tkl_total"] = boxscores["tkl_solo"] + boxscores["tkl_ast"]

    sort_cols = ["week", "season_type", "team"]
    return boxscores.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def export_boxscores(boxscores: pd.DataFrame, season: int) -> Path:
    """Write season archive CSV and one CSV per week."""
    archive_dir = Path("archive") / str(season) / "team"
    archive_dir.mkdir(parents=True, exist_ok=True)

    season_file = archive_dir / f"{season}_team_weekly_boxscores.csv"
    boxscores.to_csv(season_file, index=False, encoding="utf-8-sig")

    for week, week_df in boxscores.groupby("week", sort=True):
        week_file = archive_dir / f"week_{int(week):02d}_team_boxscore.csv"
        week_df.to_csv(week_file, index=False, encoding="utf-8-sig")

    return season_file


def main() -> None:
    print(f"Building {SEASON} team weekly boxscores...\n")

    boxscores = load_team_weekly_boxscores(SEASON)

    weeks = sorted(boxscores["week"].unique())
    teams = boxscores["team"].nunique()
    print(f"  {len(boxscores):,} team-game rows")
    print(f"  {teams} teams")
    print(f"  weeks {weeks[0]}–{weeks[-1]} ({boxscores['season_type'].nunique()} season types)\n")

    output_file = export_boxscores(boxscores, SEASON)
    print(f"Saved season file:\n  {output_file.resolve()}")
    print(f"Saved weekly files in:\n  {output_file.parent.resolve()}")

    print("\nRunning concat_team_boxscores.py...")
    subprocess.run([sys.executable, "concat_team_boxscores.py"], check=True)


if __name__ == "__main__":
    main()
