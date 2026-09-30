"""Concatenate one week's team boxscores into a dated combined file."""

from __future__ import annotations

import argparse
from pathlib import Path

import win_ssl  # noqa: F401 — must run before nfl_data_py (HTTPS downloads)

import pandas as pd

from build_team_boxscores import SEASON
from build_team_week_boxscores import WEEK
from concat_team_boxscores import add_game_context, add_team_ratings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Combine one week's team boxscores (all teams) with game context."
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
    """Read the archived weekly team CSV for one week."""
    team_dir = Path("archive") / str(season) / "team"
    week_file = team_dir / f"week_{int(week):02d}_team_boxscore.csv"

    if not week_file.exists():
        raise FileNotFoundError(
            f"Weekly file not found: {week_file.resolve()}. "
            f"Run build_team_week_boxscores.py --week {week} first."
        )

    return pd.read_csv(week_file)


def _load_rating_history(season: int, week: int) -> pd.DataFrame:
    """Stack this week with any earlier archived weeks so ratings use prior games."""
    team_dir = Path("archive") / str(season) / "team"
    frames = [load_week_boxscore_file(season, week)]
    for prior in range(1, int(week)):
        prior_file = team_dir / f"week_{prior:02d}_team_boxscore.csv"
        if prior_file.exists():
            frames.append(pd.read_csv(prior_file))
    return pd.concat(frames, ignore_index=True).drop_duplicates().reset_index(drop=True)


def concat_team_week_boxscores(season: int, week: int) -> pd.DataFrame:
    """Build one combined team boxscore dataframe for a single week."""
    history = _load_rating_history(season, week)
    combined = add_game_context(history, season)
    combined = add_team_ratings(combined)
    combined = combined[combined["week"] == week].copy()

    sort_cols = ["gameday", "team"]
    return combined.sort_values(sort_cols, kind="stable").reset_index(drop=True)


def main() -> None:
    args = parse_args()
    season = args.season
    week = args.week

    print(f"Concatenating {season} week {week} team boxscores...\n")

    combined = concat_team_week_boxscores(season, week)

    output_dir = Path("archive") / str(season) / "team"
    output_file = output_dir / f"week_{int(week):02d}_team_combined.csv"
    combined.to_csv(output_file, index=False, encoding="utf-8-sig")

    teams = combined["team"].nunique()
    print(f"  {len(combined):,} rows from {teams} teams")
    if combined["gameday"].notna().any():
        print(
            f"  date range: {combined['gameday'].min().date()} "
            f"to {combined['gameday'].max().date()}\n"
        )
    else:
        print()

    print(f"Saved week combined file:\n  {output_file.resolve()}")
    print("\nSort in Excel by team.")


if __name__ == "__main__":
    main()
