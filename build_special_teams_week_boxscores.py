"""Build special teams player boxscores for one week and archive like the full-season script."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import win_ssl  # noqa: F401 — must run before pandas HTTPS downloads

from build_special_teams_boxscores import SEASON, load_special_teams_weekly_boxscores

WEEK = 3


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export one week's special teams boxscores to archive/{season}/special_teams/."
    )
    parser.add_argument(
        "--week",
        type=int,
        default=WEEK,
        help=f"NFL week number to export (default: {WEEK}).",
    )
    parser.add_argument(
        "--season",
        type=int,
        default=SEASON,
        help=f"Season year (default: {SEASON}).",
    )
    parser.add_argument(
        "--skip-concat",
        action="store_true",
        help="Write the weekly file only; do not run the week concat.",
    )
    return parser.parse_args()


def export_week_boxscore(boxscores, season: int, week: int) -> Path:
    """Write the same weekly archive file the full-season special teams build uses."""
    archive_dir = Path("archive") / str(season) / "special_teams"
    archive_dir.mkdir(parents=True, exist_ok=True)

    week_file = archive_dir / f"week_{int(week):02d}_special_teams_boxscore.csv"
    boxscores.to_csv(week_file, index=False, encoding="utf-8-sig")
    return week_file


def main() -> None:
    args = parse_args()
    season = args.season
    week = args.week

    print(f"Building {season} special teams boxscores for week {week}...\n")

    boxscores = load_special_teams_weekly_boxscores(season)
    week_boxscores = boxscores[boxscores["week"] == week].copy()

    if week_boxscores.empty:
        available = ", ".join(str(int(w)) for w in sorted(boxscores["week"].unique()))
        raise SystemExit(
            f"No special teams rows for {season} week {week}. "
            f"Weeks in nflverse data: {available or 'none'}."
        )

    players = week_boxscores["player_id"].nunique()
    print(f"  {len(week_boxscores):,} player-week rows")
    print(f"  {players:,} unique special teams players")
    print(f"  season types: {', '.join(sorted(week_boxscores['season_type'].astype(str).unique()))}\n")

    week_file = export_week_boxscore(week_boxscores, season, week)
    print(f"Saved weekly file:\n  {week_file.resolve()}")

    if args.skip_concat:
        return

    concat_script = Path(__file__).with_name("concat_special_teams_week_boxscores.py")
    print("\nRunning concat_special_teams_week_boxscores.py...")
    subprocess.run(
        [sys.executable, str(concat_script), "--season", str(season), "--week", str(week)],
        check=True,
    )


if __name__ == "__main__":
    main()
