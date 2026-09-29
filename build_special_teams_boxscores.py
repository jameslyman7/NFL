"""Build weekly special teams player boxscores for a season and export to CSV for Excel."""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before pandas HTTPS downloads

import subprocess
import sys
from pathlib import Path

import pandas as pd

SEASON = 2026
STATS_PLAYER_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/stats_player/"
    "stats_player_week_{season}.parquet"
)
PBP_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/pbp/"
    "play_by_play_{season}.parquet"
)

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
    "fg_made": "fg_made",
    "fg_att": "fg_att",
    "fg_missed": "fg_missed",
    "fg_blocked": "fg_blocked",
    "fg_long": "fg_long",
    "pat_made": "pat_made",
    "pat_att": "pat_att",
    "pat_missed": "pat_missed",
    "pat_blocked": "pat_blocked",
    "gwfg_made": "gwfg_made",
    "gwfg_att": "gwfg_att",
    "gwfg_missed": "gwfg_missed",
    "gwfg_blocked": "gwfg_blocked",
    "punt_returns": "punt_ret",
    "punt_return_yards": "punt_ret_yds",
    "kickoff_returns": "ko_ret",
    "kickoff_return_yards": "ko_ret_yds",
    "special_teams_tds": "st_td",
}

COUNTING_STAT_COLUMNS = [
    "fg_made",
    "fg_att",
    "fg_missed",
    "fg_blocked",
    "fg_long",
    "pat_made",
    "pat_att",
    "pat_missed",
    "pat_blocked",
    "gwfg_made",
    "gwfg_att",
    "gwfg_missed",
    "gwfg_blocked",
    "punt_ret",
    "punt_ret_yds",
    "ko_ret",
    "ko_ret_yds",
    "st_td",
    "punts",
    "punt_yds",
    "punts_inside_20",
    "punts_blocked",
]

ACTIVITY_COLUMNS = [
    "special_teams_tds",
    "punt_returns",
    "punt_return_yards",
    "kickoff_returns",
    "kickoff_return_yards",
    "fg_made",
    "fg_att",
    "pat_made",
    "pat_att",
    "gwfg_att",
]

PUNTER_PBP_COLUMNS = [
    "season",
    "week",
    "season_type",
    "posteam",
    "punt_attempt",
    "punter_player_id",
    "kick_distance",
    "punt_inside_twenty",
    "punt_blocked",
]


def load_punter_weekly_stats(season: int) -> pd.DataFrame:
    """Aggregate punting stats from play-by-play (not in weekly player stats file)."""
    # Load PBP directly — nfl_data_py also pulls participation files that may 404
    # early in a season and then crashes on a NameError in its except handler.
    url = PBP_URL.format(season=season)
    pbp = pd.read_parquet(url, columns=PUNTER_PBP_COLUMNS, engine="auto")
    punts = pbp[pbp["punt_attempt"] == 1].copy()
    punts["punt_inside_twenty"] = punts["punt_inside_twenty"].fillna(0)
    punts["punt_blocked"] = punts["punt_blocked"].fillna(0)

    punter_stats = punts.groupby(
        ["season", "week", "season_type", "posteam", "punter_player_id"],
        as_index=False,
    ).agg(
        punts=("punt_attempt", "count"),
        punt_yds=("kick_distance", "sum"),
        punts_inside_20=("punt_inside_twenty", "sum"),
        punts_blocked=("punt_blocked", "sum"),
    )
    return punter_stats.rename(columns={"posteam": "team", "punter_player_id": "player_id"})


def load_special_teams_weekly_boxscores(season: int) -> pd.DataFrame:
    """Load weekly stats and shape them into a special teams boxscore dataframe."""
    url = STATS_PLAYER_URL.format(season=season)
    source_columns = list(BOXSCORE_COLUMNS.keys())
    weekly = pd.read_parquet(url, columns=source_columns, engine="auto")

    is_spec = weekly["position_group"] == "SPEC"
    has_activity = weekly[ACTIVITY_COLUMNS].fillna(0).sum(axis=1) > 0
    special_teams = weekly[is_spec | has_activity].copy()

    boxscores = special_teams.rename(columns=BOXSCORE_COLUMNS)
    punter_stats = load_punter_weekly_stats(season)
    boxscores = boxscores.merge(
        punter_stats,
        on=["season", "week", "season_type", "team", "player_id"],
        how="left",
    )

    boxscores[COUNTING_STAT_COLUMNS] = boxscores[COUNTING_STAT_COLUMNS].fillna(0)

    sort_cols = ["week", "season_type", "team", "position", "player_display_name"]
    return boxscores.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def export_boxscores(boxscores: pd.DataFrame, season: int) -> Path:
    """Write one CSV per week."""
    archive_dir = Path("archive") / str(season) / "special_teams"
    archive_dir.mkdir(parents=True, exist_ok=True)

    for week, week_df in boxscores.groupby("week", sort=True):
        week_file = archive_dir / f"week_{int(week):02d}_special_teams_boxscore.csv"
        week_df.to_csv(week_file, index=False, encoding="utf-8-sig")

    return archive_dir


def main() -> None:
    print(f"Building {SEASON} special teams weekly boxscores...\n")

    boxscores = load_special_teams_weekly_boxscores(SEASON)

    weeks = sorted(boxscores["week"].unique())
    players = boxscores["player_id"].nunique()
    kickers = boxscores.loc[boxscores["position"] == "K", "player_id"].nunique()
    punters = boxscores.loc[boxscores["position"] == "P", "player_id"].nunique()
    returners = boxscores.loc[
        (boxscores["position_group"] != "SPEC") & (boxscores["punt_ret"] + boxscores["ko_ret"] > 0),
        "player_id",
    ].nunique()

    print(f"  {len(boxscores):,} player-week rows")
    print(f"  {players:,} unique players ({kickers} K, {punters} P, {returners} return specialists)")
    print(f"  weeks {weeks[0]}–{weeks[-1]} ({boxscores['season_type'].nunique()} season types)\n")

    archive_dir = export_boxscores(boxscores, SEASON)
    print(f"Saved weekly files in:\n  {archive_dir.resolve()}")

    concat_script = Path(__file__).with_name("concat_special_teams_boxscores.py")
    print("\nRunning concat_special_teams_boxscores.py...")
    subprocess.run([sys.executable, str(concat_script)], check=True)


if __name__ == "__main__":
    main()
