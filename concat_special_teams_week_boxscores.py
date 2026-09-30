"""Concatenate one week's special teams boxscore into a dated combined file."""

from __future__ import annotations

import argparse
from pathlib import Path

import win_ssl  # noqa: F401 — must run before nfl_data_py (HTTPS downloads)

import pandas as pd

from build_special_teams_boxscores import SEASON
from build_special_teams_week_boxscores import WEEK
from concat_special_teams_boxscores import add_game_dates


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Combine one week's special teams boxscores (all teams) with game dates."
    )
    parser.add_argument(
        "--week",
        type=int,
        default=WEEK,
        help=f"NFL week number to combine (default: {WEEK}).",
    )
    parser.add_argument(
        "--season",
        type=int,
        default=SEASON,
        help=f"Season year (default: {SEASON}).",
    )
    return parser.parse_args()


def load_week_boxscore_file(season: int, week: int) -> pd.DataFrame:
    """Read the archived weekly special teams CSV for one week."""
    st_dir = Path("archive") / str(season) / "special_teams"
    week_file = st_dir / f"week_{int(week):02d}_special_teams_boxscore.csv"

    if not week_file.exists():
        raise FileNotFoundError(
            f"Weekly file not found: {week_file.resolve()}. "
            f"Run build_special_teams_week_boxscores.py --week {week} first."
        )

    return pd.read_csv(week_file)


def concat_special_teams_week_boxscores(season: int, week: int) -> pd.DataFrame:
    """Build one combined special teams boxscore dataframe for a single week."""
    boxscores = load_week_boxscore_file(season, week)
    boxscores = boxscores[boxscores["week"] == week].copy()
    combined = add_game_dates(boxscores, season)

    sort_cols = ["gameday", "team", "player_display_name"]
    return combined.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def main() -> None:
    args = parse_args()
    season = args.season
    week = args.week

    print(f"Concatenating {season} week {week} special teams boxscores...\n")

    combined = concat_special_teams_week_boxscores(season, week)

    output_dir = Path("archive") / str(season) / "special_teams"
    output_file = output_dir / f"week_{int(week):02d}_special_teams_combined.csv"
    combined.to_csv(output_file, index=False, encoding="utf-8-sig")

    teams = combined["team"].nunique()
    players = combined["player_id"].nunique()
    print(f"  {len(combined):,} rows from {teams} teams")
    print(f"  {players:,} unique players")
    if combined["gameday"].notna().any():
        print(
            f"  date range: {combined['gameday'].min().date()} "
            f"to {combined['gameday'].max().date()}\n"
        )
    else:
        print()

    print(f"Saved week combined file:\n  {output_file.resolve()}")
    print("\nSort in Excel by team, then player_display_name.")


if __name__ == "__main__":
    main()
