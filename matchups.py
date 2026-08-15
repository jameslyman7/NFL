"""Scrape NFL matchup odds from VegasInsider into a structured CSV."""

from __future__ import annotations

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

ODDS_URL = "https://www.vegasinsider.com/nfl/odds/las-vegas/"
# Examples: 2026-reg-1, 2026-pre-1, 2025-reg-18
WEEK_PARAM = "2026-reg-1"
OUTPUT_CSV = Path("matchup_data.csv")
LOCAL_TZ = ZoneInfo("America/Los_Angeles")

# Normalize VegasInsider abbreviations to nflverse-style codes.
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


def team_code(name: str, abbr: str | None = None) -> str:
    """Map a nickname / site abbr to nflverse-style team code."""
    if abbr:
        normalized = ABBR_MAP.get(abbr.upper(), abbr.upper())
        if normalized in {
            "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN",
            "DET", "GB", "HOU", "IND", "JAX", "KC", "LA", "LAC", "LV", "MIA",
            "MIN", "NE", "NO", "NYG", "NYJ", "PHI", "PIT", "SEA", "SF", "TB",
            "TEN", "WAS",
        }:
            return normalized
    return TEAM_CODES.get(name, name)


def clean_spread(value: str) -> str:
    """Extract the point spread number, ignoring juice / N/A."""
    text = (value or "").replace("\n", " ").strip()
    if not text or text.upper() == "N/A":
        return ""
    text = text.replace("--", "-")
    match = re.search(r"[+-]?\d+(?:\.\d+)?", text)
    return match.group(0) if match else ""


def clean_total(value: str) -> str:
    """Extract the total points number, stripping o/u prefixes and juice."""
    text = (value or "").replace("\n", " ").strip()
    if not text or text.upper() == "N/A":
        return ""
    match = re.search(r"[ouOU]?\s*(\d+(?:\.\d+)?)", text)
    return match.group(1) if match else ""


def extract_line(row: Tag, *, kind: str = "spread") -> str:
    """Pull open/book/consensus line; skip empty and N/A cells."""
    cells = row.select("td.game-odds")
    if not cells:
        return ""

    # Prefer consensus (last), then open (first), then remaining books.
    order = [len(cells) - 1, 0] + list(range(1, len(cells) - 1))
    cleaner = clean_total if kind == "total" else clean_spread
    for index in order:
        cell = cells[index]
        value = cell.select_one(".data-value")
        text = value.get_text(" ", strip=True) if value else cell.get_text(" ", strip=True)
        cleaned = cleaner(text)
        if cleaned:
            return cleaned
    return ""


def parse_kickoff(iso_value: str | None) -> tuple[str, str]:
    """Convert ISO UTC kickoff to local date and time strings."""
    if not iso_value:
        return "", ""
    kickoff = datetime.fromisoformat(iso_value.replace("Z", "+00:00")).astimezone(LOCAL_TZ)
    return kickoff.strftime("%Y-%m-%d"), kickoff.strftime("%H:%M")


def build_driver() -> webdriver.Edge:
    options = Options()
    options.add_argument("--window-size=1600,1200")
    # Use Selenium Manager so the driver matches the installed Edge version.
    return webdriver.Edge(options=options)


def load_odds_page(driver: webdriver.Edge, week_param: str) -> str:
    """Open the odds board for a week and wait for game rows."""
    url = f"{ODDS_URL}?week={week_param}"
    driver.get(url)
    time.sleep(8)

    scroll_box = None
    for css in (".container-body.scroll", ".module-body", "body"):
        found = driver.find_elements(By.CSS_SELECTOR, css)
        if found:
            scroll_box = found[0]
            break

    previous = -1
    stable_rounds = 0
    for _ in range(20):
        team_count = len(driver.find_elements(By.CSS_SELECTOR, "tbody.odds-table-spread--0 .game-team"))
        if team_count == previous and team_count > 0:
            stable_rounds += 1
            if stable_rounds >= 3:
                break
        else:
            stable_rounds = 0
        previous = team_count
        if scroll_box is not None:
            driver.execute_script(
                "arguments[0].scrollTop = arguments[0].scrollHeight;",
                scroll_box,
            )
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1.0)

    return driver.page_source


def parse_odds_tables(html: str, week_param: str) -> pd.DataFrame:
    """Parse spread/total tables into one row per matchup."""
    season, week_label, week_number = parse_week_param(week_param)
    soup = BeautifulSoup(html, "html.parser")

    spread_body = soup.select_one("tbody.odds-table-spread--0")
    total_body = soup.select_one("tbody.odds-table-total--0")
    if spread_body is None:
        raise RuntimeError("Could not find spread odds table on the page.")

    totals_by_team: dict[str, str] = {}
    if total_body is not None:
        for row in total_body.select("tr"):
            team = row.select_one("a.team-name")
            if team is None:
                continue
            name = team.get_text(" ", strip=True)
            totals_by_team[name] = extract_line(row, kind="total")

    results: list[dict[str, object]] = []
    pending_away: dict[str, object] | None = None
    pending_time: Tag | None = None

    for row in spread_body.select("tr"):
        time_cell = row.select_one(".game-time")
        if time_cell is not None:
            pending_time = time_cell

        team = row.select_one("a.team-name")
        if team is None:
            continue

        name = team.get_text(" ", strip=True)
        code = team_code(name, team.get("data-abbr"))
        spread = extract_line(row, kind="spread")
        total = totals_by_team.get(name, "")

        if pending_away is None:
            kickoff_span = None
            if pending_time is not None:
                kickoff_span = pending_time.select_one('span[data-role="localtime"]')
            date_str, time_str = parse_kickoff(
                kickoff_span.get("data-value") if kickoff_span is not None else None
            )
            pending_away = {
                "week": week_number,
                "week_label": week_label,
                "season": season,
                "date": date_str,
                "time": time_str,
                "away_team": name,
                "away_code": code,
                "away_spread": spread,
                "total": total,
            }
            continue

        results.append(
            {
                **pending_away,
                "home_team": name,
                "home_code": code,
                "home_spread": spread,
                "total": pending_away.get("total") or total,
            }
        )
        pending_away = None
        pending_time = None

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
    return pd.DataFrame(results, columns=columns)


def main() -> None:
    print(f"Scraping VegasInsider odds ({WEEK_PARAM})...\n")
    driver = build_driver()
    try:
        html = load_odds_page(driver, WEEK_PARAM)
        df = parse_odds_tables(html, WEEK_PARAM)
    finally:
        driver.quit()

    if df.empty:
        raise RuntimeError("No matchups were parsed. Try a different WEEK_PARAM or check the page.")

    df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
    print(df.to_string(index=False))
    print(f"\nSaved {len(df)} matchups to {OUTPUT_CSV.resolve()}")


if __name__ == "__main__":
    main()
