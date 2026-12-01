"""Build a combined per-team schedule CSV for a season, ready for Excel."""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before nfl_data_py (HTTPS downloads)

from pathlib import Path

import nfl_data_py as nfl
import nflverse_schedules
import pandas as pd

SEASON = 2026

OUTPUT_COLUMNS = [
    "gameday",
    "weekday",
    "gametime",
    "season",
    "season_type",
    "week",
    "team",
    "opponent",
    "home_away",
    "div_game",
    "location",
    "stadium",
    "roof",
    "surface",
    "team_rest",
    "team_spread",
    "ats",
    "total_line",
    "total_points",
    "over_under",
    "team_score",
    "opponent_score",
    "team_qb",
    "opponent_qb",
    "team_coach",
    "opponent_coach",
    "game_id",
]


def _team_view(schedule: pd.DataFrame, side: str) -> pd.DataFrame:
    """Reshape game rows into one row per team."""
    if side == "home":
        team_col, opp_col = "home_team", "away_team"
        home_away = "Home"
        score_team, score_opp = "home_score", "away_score"
        rest_col = "home_rest"
        qb_team, qb_opp = "home_qb_name", "away_qb_name"
        coach_team, coach_opp = "home_coach", "away_coach"
        spread_sign = -1
    else:
        team_col, opp_col = "away_team", "home_team"
        home_away = "Away"
        score_team, score_opp = "away_score", "home_score"
        rest_col = "away_rest"
        qb_team, qb_opp = "away_qb_name", "home_qb_name"
        coach_team, coach_opp = "away_coach", "home_coach"
        spread_sign = 1

    view = schedule.copy()
    view["team"] = view[team_col]
    view["opponent"] = view[opp_col]
    view["home_away"] = home_away
    view["team_score"] = view[score_team]
    view["opponent_score"] = view[score_opp]
    view["team_rest"] = view[rest_col]
    view["team_qb"] = view[qb_team]
    view["opponent_qb"] = view[qb_opp]
    view["team_coach"] = view[coach_team]
    view["opponent_coach"] = view[coach_opp]
    view["team_spread"] = view["spread_line"] * spread_sign
    view["season_type"] = view["game_type"]

    return view


def _add_total_points_and_over_under(team_schedules: pd.DataFrame) -> pd.DataFrame:
    """Derive actual total points and whether the game went over or under the line."""
    team_schedules = team_schedules.copy()
    team_schedules["total_points"] = (
        team_schedules["team_score"] + team_schedules["opponent_score"]
    )

    has_result = team_schedules["total_points"].notna() & team_schedules["total_line"].notna()
    over = has_result & (team_schedules["total_points"] > team_schedules["total_line"])
    under = has_result & (team_schedules["total_points"] < team_schedules["total_line"])
    push = has_result & (team_schedules["total_points"] == team_schedules["total_line"])

    team_schedules["over_under"] = pd.NA
    team_schedules.loc[over, "over_under"] = "Over"
    team_schedules.loc[under, "over_under"] = "Under"
    team_schedules.loc[push, "over_under"] = "Push"

    return team_schedules


def _add_ats(team_schedules: pd.DataFrame) -> pd.DataFrame:
    """Derive whether each team covered the spread (ATS)."""
    team_schedules = team_schedules.copy()
    margin = team_schedules["team_score"] - team_schedules["opponent_score"]
    ats_margin = margin + team_schedules["team_spread"]

    has_result = (
        team_schedules["team_score"].notna()
        & team_schedules["opponent_score"].notna()
        & team_schedules["team_spread"].notna()
    )
    covered = has_result & (ats_margin > 0)
    not_covered = has_result & (ats_margin < 0)
    push = has_result & (ats_margin == 0)

    team_schedules["ats"] = pd.NA
    team_schedules.loc[covered, "ats"] = "Covered"
    team_schedules.loc[not_covered, "ats"] = "Not Covered"
    team_schedules.loc[push, "ats"] = "Push"

    return team_schedules


def build_team_schedules(season: int) -> pd.DataFrame:
    """Fetch the season schedule and stack home/away views for every team."""
    schedule = nflverse_schedules.import_schedules([season])
    team_schedules = pd.concat(
        [_team_view(schedule, "home"), _team_view(schedule, "away")],
        ignore_index=True,
    )
    team_schedules["gameday"] = pd.to_datetime(team_schedules["gameday"])
    team_schedules = _add_total_points_and_over_under(team_schedules)
    team_schedules = _add_ats(team_schedules)

    available = [col for col in OUTPUT_COLUMNS if col in team_schedules.columns]
    sort_cols = ["team", "gameday", "gametime"]
    return (
        team_schedules[available]
        .sort_values(sort_cols, kind="stable")
        .reset_index(drop=True)
    )


def export_team_schedules(team_schedules: pd.DataFrame, season: int) -> Path:
    """Write the combined team schedule CSV."""
    output_dir = Path("archive") / str(season) / "schedule"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_file = output_dir / f"{season}_team_schedules.csv"
    team_schedules.to_csv(output_file, index=False, encoding="utf-8-sig")
    return output_file


def main() -> None:
    print(f"Building {SEASON} team schedules...\n")

    team_schedules = build_team_schedules(SEASON)

    teams = team_schedules["team"].nunique()
    games_per_team = team_schedules.groupby("team").size()
    print(f"  {len(team_schedules):,} team-game rows")
    print(f"  {teams} teams, {games_per_team.min()}–{games_per_team.max()} games each")
    print(
        f"  date range: {team_schedules['gameday'].min().date()} "
        f"to {team_schedules['gameday'].max().date()}\n"
    )

    output_file = export_team_schedules(team_schedules, SEASON)
    print(f"Saved combined schedule:\n  {output_file.resolve()}")
    print("\nOpen in Excel and filter/sort by team, gameday, or week.")


if __name__ == "__main__":
    main()
