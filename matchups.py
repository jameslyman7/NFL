"""Scrape upcoming NFL matchup odds from VegasInsider into a structured CSV."""

from __future__ import annotations

import argparse
import re
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from bs4 import BeautifulSoup, Tag
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options

MATCHUPS_URL = "https://www.vegasinsider.com/nfl/matchups/"
# Used when no --week is given. Empty uses the page's current/upcoming week.
# Examples: 2026-reg-3, 2026-pre-1
WEEK_PARAM = ""
OUTPUT_CSV = Path("matchup_data.csv")
LOCAL_TZ = ZoneInfo("America/Los_Angeles")

ABBR_MAP = {
    "LAR": "LA",
    "WSH": "WAS",
    "WAS": "WAS",
    "JAC": "JAX",
    "ARZ": "ARI",
    "GBP": "GB",
    "KCC": "KC",
    "NOS": "NO",
    "SFO": "SF",
    "TBB": "TB",
    "NEP": "NE",
}

TEAM_CODES = {
    "Cardinals": "ARI",
    "Falcons": "ATL",
    "Ravens": "BAL",
    "Bills": "BUF",
    "Panthers": "CAR",
    "Bears": "CHI",
    "Bengals": "CIN",
    "Browns": "CLE",
    "Cowboys": "DAL",
    "Broncos": "DEN",
    "Lions": "DET",
    "Packers": "GB",
    "Texans": "HOU",
    "Colts": "IND",
    "Jaguars": "JAX",
    "Chiefs": "KC",
    "Raiders": "LV",
    "Chargers": "LAC",
    "Rams": "LA",
    "Dolphins": "MIA",
    "Vikings": "MIN",
    "Patriots": "NE",
    "Saints": "NO",
    "Giants": "NYG",
    "Jets": "NYJ",
    "Eagles": "PHI",
    "Steelers": "PIT",
    "49ers": "SF",
    "Seahawks": "SEA",
    "Buccaneers": "TB",
    "Titans": "TEN",
    "Commanders": "WAS",
}

VALID_CODES = set(TEAM_CODES.values())


def parse_week_param(week_param: str) -> tuple[int | None, str, int | None]:
    """Return (season, week_label, week_number) from a VegasInsider week query value."""
    match = re.fullmatch(r"(\d{4})-(pre|reg|post)-(\d+)", week_param)
    if not match:
        return None, week_param, None

    season = int(match.group(1))
    kind = match.group(2)
    number = int(match.group(3))
    if kind == "pre":
        label = "HOF Game" if number == 0 else f"Pre {number}"
        return season, label, number
    if kind == "reg":
        return season, f"Week {number}", number
    return season, f"Post {number}", number


def detect_week(soup: BeautifulSoup) -> tuple[int | None, str, int | None]:
    """Read season/week from the matchups week picker / heading."""
    year_el = soup.select_one(".week-picker-year [data-role='openable']")
    season = None
    if year_el is not None:
        year_match = re.search(r"(\d{4})", year_el.get_text(" ", strip=True))
        if year_match:
            season = int(year_match.group(1))

    heading = soup.select_one("h2")
    text = heading.get_text(" ", strip=True) if heading is not None else ""
    week_el = soup.select_one(".week-picker-week [data-role='openable']")
    if week_el is not None:
        text = week_el.get_text(" ", strip=True) or text

    if re.search(r"HOF", text, re.I):
        return season, "HOF Game", 0
    pre = re.search(r"Pre\s+(\d+)", text, re.I)
    if pre:
        number = int(pre.group(1))
        return season, f"Pre {number}", number
    week = re.search(r"Week\s+(\d+)", text, re.I)
    if week:
        number = int(week.group(1))
        return season, f"Week {number}", number
    post_labels = {
        "wild card": (1, "Wild Card"),
        "div round": (2, "Div Round"),
        "conf champ": (3, "Conf Champ"),
        "super bowl": (4, "Super Bowl"),
    }
    lowered = text.lower()
    for key, (number, label) in post_labels.items():
        if key in lowered:
            return season, label, number
    return season, text or "current", None


def team_code(name: str, abbr: str | None = None) -> str:
    """Map a nickname / site abbr to nflverse-style team code."""
    if abbr:
        normalized = ABBR_MAP.get(abbr.upper(), abbr.upper())
        if normalized in VALID_CODES:
            return normalized
    return TEAM_CODES.get(name, name)


def opposite_spread(line: str) -> str:
    """Flip the sign of a point spread."""
    if not line:
        return ""
    if line.startswith("-"):
        return f"+{line[1:]}"
    if line.startswith("+"):
        return f"-{line[1:]}"
    return f"-{line}"


def clean_spread_value(value: str) -> str:
    """Keep the numeric spread, preserving sign."""
    text = (value or "").replace("\n", " ").replace("--", "-").strip()
    if not text or text.upper() in {"N/A", "PK", "EVEN"}:
        return "0" if text.upper() in {"PK", "EVEN"} else ""
    match = re.search(r"[+-]?\d+(?:\.\d+)?", text)
    return match.group(0) if match else ""


def clean_total(value: str) -> str:
    """Extract the total points number, stripping o/u prefixes and juice."""
    text = (value or "").replace("\n", " ").strip()
    if not text or text.upper() == "N/A":
        return ""
    match = re.search(r"[ouOU]?\s*(\d+(?:\.\d+)?)", text)
    return match.group(1) if match else ""


def assign_spreads(
    consensus_spread: str,
    away_name: str,
    away_code: str,
    home_name: str,
    home_code: str,
) -> tuple[str, str]:
    """Turn 'GB -5.5' into away/home spreads."""
    text = (consensus_spread or "").replace("\n", " ").replace("--", "-").strip()
    if not text or text.upper() == "N/A":
        return "", ""

    match = re.search(
        r"([A-Za-z]{2,3})\s*([+-]?\d+(?:\.\d+)?)",
        text,
    )
    if not match:
        line = clean_spread_value(text)
        return line, opposite_spread(line)

    fav_token = match.group(1)
    line = match.group(2)
    if not line.startswith(("+", "-")):
        line = f"-{line}"
    fav_code = team_code(fav_token, fav_token)
    if fav_code == away_code or fav_token.lower() == away_name.lower():
        return line, opposite_spread(line)
    if fav_code == home_code or fav_token.lower() == home_name.lower():
        return opposite_spread(line), line
    return line, opposite_spread(line)


def parse_kickoff(iso_value: str | None) -> tuple[str, str]:
    """Convert ISO UTC kickoff to local date and time strings."""
    if not iso_value:
        return "", ""
    kickoff = datetime.fromisoformat(iso_value.replace("Z", "+00:00")).astimezone(LOCAL_TZ)
    return kickoff.strftime("%Y-%m-%d"), kickoff.strftime("%H:%M")


def build_driver() -> webdriver.Edge:
    options = Options()
    options.add_argument("--window-size=1600,1200")
    return webdriver.Edge(options=options)


def load_matchups_page(driver: webdriver.Edge, week_param: str) -> str:
    """Open the matchups board, optionally pinned to a week."""
    url = f"{MATCHUPS_URL}?week={week_param}" if week_param else MATCHUPS_URL
    driver.get(url)
    time.sleep(8)

    previous = -1
    stable_rounds = 0
    for _ in range(15):
        team_count = len(driver.find_elements(By.CSS_SELECTOR, "a.team-name"))
        if team_count == previous and team_count > 0:
            stable_rounds += 1
            if stable_rounds >= 3:
                break
        else:
            stable_rounds = 0
        previous = team_count
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(0.8)

    return driver.page_source


def _row_line(row: Tag, kind: str) -> str:
    cell = row.select_one(f'td[data-filter="{kind}"]')
    if cell is None:
        cells = row.select("td")
        index = 1 if kind == "spread" else 2
        if len(cells) <= index:
            return ""
        cell = cells[index]
    return cell.get_text(" ", strip=True)


def parse_matchups_table(html: str, week_param: str) -> pd.DataFrame:
    """Parse the matchups trends table into one row per game."""
    soup = BeautifulSoup(html, "html.parser")
    if week_param:
        season, week_label, week_number = parse_week_param(week_param)
    else:
        season, week_label, week_number = detect_week(soup)

    table = soup.select_one("table.odds-table")
    if table is None:
        raise RuntimeError("Could not find matchups table on the page.")

    results: list[dict[str, object]] = []
    pending_time: Tag | None = None
    teams: list[Tag] = []
    consensus_row: Tag | None = None
    open_row: Tag | None = None

    def flush() -> None:
        nonlocal pending_time, teams, consensus_row, open_row
        if len(teams) < 2:
            pending_time = None
            teams = []
            consensus_row = None
            open_row = None
            return

        away, home = teams[0], teams[1]
        away_name = away.get_text(" ", strip=True)
        home_name = home.get_text(" ", strip=True)
        away_code = team_code(away_name, away.get("data-abbr"))
        home_code = team_code(home_name, home.get("data-abbr"))

        line_row = consensus_row or open_row
        spread_text = _row_line(line_row, "spread") if line_row is not None else ""
        total_text = _row_line(line_row, "total") if line_row is not None else ""
        away_spread, home_spread = assign_spreads(
            spread_text, away_name, away_code, home_name, home_code
        )

        kickoff_span = None
        if pending_time is not None:
            kickoff_span = pending_time.select_one('[data-role="localtime"]')
        date_str, time_str = parse_kickoff(
            kickoff_span.get("data-value") if kickoff_span is not None else None
        )

        results.append(
            {
                "week": week_number,
                "week_label": week_label,
                "season": season,
                "date": date_str,
                "time": time_str,
                "away_team": away_name,
                "away_code": away_code,
                "home_team": home_name,
                "home_code": home_code,
                "away_spread": away_spread,
                "home_spread": home_spread,
                "total": clean_total(total_text),
            }
        )
        pending_time = None
        teams = []
        consensus_row = None
        open_row = None

    for row in table.select("tr"):
        time_cell = row.select_one("th.game-time, .game-time")
        if time_cell is not None and row.select_one('[data-role="localtime"]') is not None:
            if teams:
                flush()
            pending_time = time_cell
            continue

        team = row.select_one("a.team-name")
        if team is not None:
            teams.append(team)
            continue

        classes = row.get("class") or []
        if "current" in classes:
            consensus_row = row
        elif "open" in classes:
            open_row = row

    if teams:
        flush()

    columns = [
        "week",
        "week_label",
        "season",
        "date",
        "time",
        "away_team",
        "away_code",
        "home_team",
        "home_code",
        "away_spread",
        "home_spread",
        "total",
    ]
    return pd.DataFrame(results, columns=columns).drop_duplicates(
        subset=["away_code", "home_code", "date", "time"],
        keep="first",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape VegasInsider NFL matchups into matchup_data.csv."
    )
    parser.add_argument(
        "--week",
        type=int,
        help="Regular-season week to scrape (e.g. 10). Default: WEEK_PARAM in this file.",
    )
    parser.add_argument(
        "--season",
        type=int,
        help="Season year, used with --week (default: the year in WEEK_PARAM, else this year).",
    )
    return parser.parse_args()


def resolve_week_param(week: int | None, season: int | None) -> str:
    """--week/--season win over WEEK_PARAM; with neither, WEEK_PARAM is used as is."""
    if week is None:
        if season is not None:
            raise SystemExit("--season needs --week as well.")
        return WEEK_PARAM
    if season is None:
        param_season, _, _ = parse_week_param(WEEK_PARAM)
        season = param_season or datetime.now().year
    return f"{season}-reg-{week}"


def main() -> None:
    args = parse_args()
    week_param = resolve_week_param(args.week, args.season)
    target = week_param or "current week"
    print(f"Scraping VegasInsider matchups ({target})...\n")
    driver = build_driver()
    try:
        html = load_matchups_page(driver, week_param)
        df = parse_matchups_table(html, week_param)
    finally:
        driver.quit()

    if df.empty:
        raise RuntimeError("No matchups were parsed. Check the matchups page or the week.")

    df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
    print(df.to_string(index=False))
    print(f"\nSaved {len(df)} matchups to {OUTPUT_CSV.resolve()}")


if __name__ == "__main__":
    main()
