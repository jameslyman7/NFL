"""Quick test drive of nfl-data-py — loads a few datasets and prints summaries."""

import win_ssl  # noqa: F401 — must run before nfl_data_py (HTTPS downloads)

import nfl_data_py as nfl
import nflverse_schedules
SEASON = 2025


def main() -> None:
    print(f"=== nfl-data-py test drive ({SEASON} season) ===\n")

    # 1. Schedules — small, fast, good sanity check
    print("Loading schedule...")
    schedule = nflverse_schedules.import_schedules([SEASON])
    print(f"  {len(schedule):,} games")
    print(schedule[["week", "gameday", "away_team", "home_team", "away_score", "home_score"]].head(3))
    print()

    # 2. Weekly player stats — core for fantasy / player analytics
    print("Loading weekly player stats...")
    weekly = nfl.import_weekly_data(
        [SEASON],
        columns=["player_name", "position", "recent_team", "week", "passing_yards", "rushing_yards", "receiving_yards", "fantasy_points_ppr"],
        downcast=True,
    )
    top_scorers = (
        weekly.groupby("player_name", as_index=False)["fantasy_points_ppr"]
        .sum()
        .sort_values("fantasy_points_ppr", ascending=False)
        .head(10)
    )
    print(f"  {len(weekly):,} player-week rows")
    print("  Top 10 PPR scorers (regular season total):")
    print(top_scorers.to_string(index=False))
    print()

    # 3. Play-by-play — limit columns to keep the first download manageable
    print("Loading play-by-play (subset of columns)...")
    pbp = nfl.import_pbp_data(
        [SEASON],
        columns=["game_id", "week", "posteam", "defteam", "play_type", "yards_gained", "epa"],
        downcast=True,
    )
    pass_epa = (
        pbp[pbp["play_type"] == "pass"]
        .groupby("posteam")["epa"]
        .mean()
        .sort_values(ascending=False)
        .head(5)
    )
    print(f"  {len(pbp):,} plays")
    print("  Top 5 teams by avg EPA per pass play:")
    for team, epa in pass_epa.items():
        print(f"    {team}: {epa:.3f}")
    print()

    print("Done — nfl-data-py is working.")


if __name__ == "__main__":
    main()
