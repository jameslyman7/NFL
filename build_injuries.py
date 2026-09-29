"""Build current NFL injury reports: one CSV per team plus a combined file.

Primary source: ESPN injury board (https://www.espn.com/nfl/injuries),
loaded with Edge/Selenium to clear ESPN's bot challenge.
Fallbacks: VegasInsider live board, then latest nflverse week.
"""

from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import win_ssl  # noqa: F401 — must run before pandas HTTPS downloads

import pandas as pd
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

SEASON = 2026
ESPN_INJURIES_URL = "https://www.espn.com/nfl/injuries"
VEGASINSIDER_INJURIES_URL = "https://www.vegasinsider.com/nfl/injuries/"
INJURIES_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/injuries/"
    "injuries_{season}.parquet"
)

# ESPN table titles use full team names.
TEAM_NAMES = {
    "Arizona Cardinals": "ARI",
    "Atlanta Falcons": "ATL",
    "Baltimore Ravens": "BAL",
    "Buffalo Bills": "BUF",
    "Carolina Panthers": "CAR",
    "Chicago Bears": "CHI",
    "Cincinnati Bengals": "CIN",
    "Cleveland Browns": "CLE",
    "Dallas Cowboys": "DAL",
    "Denver Broncos": "DEN",
    "Detroit Lions": "DET",
    "Green Bay Packers": "GB",
    "Houston Texans": "HOU",
    "Indianapolis Colts": "IND",
    "Jacksonville Jaguars": "JAX",
    "Kansas City Chiefs": "KC",
    "Las Vegas Raiders": "LV",
    "Los Angeles Chargers": "LAC",
    "Los Angeles Rams": "LA",
    "Miami Dolphins": "MIA",
    "Minnesota Vikings": "MIN",
    "New England Patriots": "NE",
    "New Orleans Saints": "NO",
    "New York Giants": "NYG",
    "New York Jets": "NYJ",
    "Philadelphia Eagles": "PHI",
    "Pittsburgh Steelers": "PIT",
    "San Francisco 49ers": "SF",
    "Seattle Seahawks": "SEA",
    "Tampa Bay Buccaneers": "TB",
    "Tennessee Titans": "TEN",
    "Washington Commanders": "WAS",
}

# Nickname headings used by VegasInsider.
TEAM_NICKNAMES = {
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

ALL_TEAMS = list(TEAM_NAMES.values())

OUTPUT_COLUMNS = [
    "season",
    "team",
    "position",
    "player_display_name",
    "injury",
    "status",
    "return_date",
    "comment",
    "player_id",
    "source",
    "scraped_at",
]

PLAYER_INJURY_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<injury>[^)]+)\)\s*$")
INJURY_IN_COMMENT_RE = re.compile(r"\(([A-Za-z][A-Za-z0-9 /-]{0,40})\)")
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    )
}


def _fetch_text(url: str, timeout: int = 45) -> str:
    req = urllib.request.Request(url, headers=REQUEST_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", "ignore")


def _build_edge_driver() -> webdriver.Edge:
    options = Options()
    options.add_argument("--window-size=1600,1200")
    # Headless often fails ESPN's AWS WAF challenge; use a normal Edge window.
    return webdriver.Edge(options=options)


def _fetch_espn_injuries_html() -> str:
    """Load ESPN injuries through Edge so the AWS WAF challenge can complete."""
    driver = _build_edge_driver()
    try:
        driver.get(ESPN_INJURIES_URL)
        WebDriverWait(driver, 45).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div.ResponsiveTable"))
        )
        time.sleep(2)
        return driver.page_source
    finally:
        driver.quit()


def _parse_player_cell(text: str) -> tuple[str, str]:
    """Split 'Name (Injury)' into name and injury description."""
    cleaned = " ".join((text or "").split())
    match = PLAYER_INJURY_RE.match(cleaned)
    if not match:
        return cleaned, ""
    return match.group("name").strip(), match.group("injury").strip()


def _injury_from_comment(comment: str) -> str:
    """Pull a short injury label out of ESPN comment text when present."""
    match = INJURY_IN_COMMENT_RE.search(comment or "")
    return match.group(1).strip() if match else ""


def scrape_espn_injuries(season: int) -> pd.DataFrame:
    """Scrape the live ESPN NFL injury board (one table per team)."""
    html = _fetch_espn_injuries_html()
    soup = BeautifulSoup(html, "html.parser")
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    rows: list[dict[str, object]] = []

    for block in soup.select("div.ResponsiveTable"):
        title = block.select_one("div.Table__Title")
        if title is None:
            continue
        name_span = title.select_one("span.injuries__teamName")
        team_name = (
            name_span.get_text(" ", strip=True)
            if name_span is not None
            else title.get_text(" ", strip=True)
        )
        team = TEAM_NAMES.get(team_name)
        if team is None:
            continue

        table = block.select_one("table")
        if table is None:
            continue

        for tr in table.select("tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(cells) < 4:
                continue
            player_name, position, return_date, status = cells[:4]
            comment = cells[4] if len(cells) > 4 else ""
            if not player_name or player_name.upper() == "NAME":
                continue
            rows.append(
                {
                    "season": season,
                    "team": team,
                    "position": position,
                    "player_display_name": player_name,
                    "injury": _injury_from_comment(comment),
                    "status": status,
                    "return_date": return_date,
                    "comment": comment,
                    "player_id": "",
                    "source": "espn",
                    "scraped_at": scraped_at,
                }
            )

    if not rows:
        raise RuntimeError(f"No injuries parsed from ESPN ({ESPN_INJURIES_URL}).")

    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


def scrape_vegasinsider_injuries(season: int) -> pd.DataFrame:
    """Scrape the live VegasInsider injury board as a fallback."""
    html = _fetch_text(VEGASINSIDER_INJURIES_URL)
    soup = BeautifulSoup(html, "html.parser")
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    rows: list[dict[str, object]] = []

    for heading in soup.find_all(["h2", "h3"]):
        title = heading.get_text(" ", strip=True)
        if not title.lower().endswith("injuries"):
            continue
        nickname = title[: -len("injuries")].strip()
        team = TEAM_NICKNAMES.get(nickname)
        if team is None:
            continue

        table = heading.find_next("table", class_="injuries-table")
        if table is None:
            table = heading.find_next("table")
        if table is None:
            continue

        for tr in table.select("tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            if len(cells) < 3 or cells[0].lower() == "pos":
                continue
            position, player_cell, status = cells[0], cells[1], cells[2]
            if not player_cell:
                continue
            name, injury = _parse_player_cell(player_cell)
            rows.append(
                {
                    "season": season,
                    "team": team,
                    "position": position,
                    "player_display_name": name,
                    "injury": injury,
                    "status": status,
                    "return_date": "",
                    "comment": "",
                    "player_id": "",
                    "source": "vegasinsider",
                    "scraped_at": scraped_at,
                }
            )

    if not rows:
        raise RuntimeError(
            f"No injuries parsed from VegasInsider ({VEGASINSIDER_INJURIES_URL})."
        )

    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


def load_nflverse_current_injuries(season: int) -> pd.DataFrame:
    """Load the latest week from nflverse as a last-resort fallback."""
    url = INJURIES_URL.format(season=season)
    raw = pd.read_parquet(url, engine="auto")
    if raw.empty:
        raise ValueError(f"nflverse injuries file is empty for {season}")

    latest_week = int(raw["week"].max())
    current = raw[raw["week"] == latest_week].copy()
    if current.empty:
        raise ValueError(f"No nflverse injury rows for latest week {latest_week}")

    meaningful = current[
        current["report_status"].notna()
        | current["report_primary_injury"].notna()
        | current["practice_primary_injury"].notna()
    ]
    if meaningful.empty:
        meaningful = current

    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    injuries = pd.DataFrame(
        {
            "season": meaningful["season"],
            "team": meaningful["team"],
            "position": meaningful["position"],
            "player_display_name": meaningful["full_name"],
            "injury": meaningful["report_primary_injury"].fillna(
                meaningful["practice_primary_injury"]
            ),
            "status": meaningful["report_status"].fillna(meaningful["practice_status"]),
            "return_date": "",
            "comment": "",
            "player_id": meaningful["gsis_id"],
            "source": f"nflverse_week_{latest_week}",
            "scraped_at": scraped_at,
        }
    )
    return injuries[OUTPUT_COLUMNS].reset_index(drop=True)


def load_current_injuries(season: int) -> tuple[pd.DataFrame, str]:
    """Prefer ESPN; fall back to VegasInsider, then nflverse."""
    try:
        injuries = scrape_espn_injuries(season)
        return injuries, "espn"
    except (urllib.error.HTTPError, urllib.error.URLError, OSError, RuntimeError) as exc:
        print(f"ESPN injuries unavailable ({exc}). Trying VegasInsider...\n")

    try:
        injuries = scrape_vegasinsider_injuries(season)
        return injuries, "vegasinsider"
    except (urllib.error.HTTPError, urllib.error.URLError, OSError, RuntimeError) as exc:
        print(f"VegasInsider unavailable ({exc}). Falling back to nflverse...\n")

    injuries = load_nflverse_current_injuries(season)
    return injuries, str(injuries["source"].iloc[0])


def export_injuries(injuries: pd.DataFrame, season: int) -> Path:
    """Write one CSV per team plus a season combined file."""
    archive_dir = Path("archive") / str(season) / "injuries"
    archive_dir.mkdir(parents=True, exist_ok=True)

    for old in archive_dir.glob("week_*_injuries.csv"):
        old.unlink()

    sort_cols = ["team", "position", "player_display_name"]
    injuries = injuries.sort_values(sort_cols, kind="stable").reset_index(drop=True)

    for team in ALL_TEAMS:
        team_df = injuries[injuries["team"] == team][OUTPUT_COLUMNS]
        team_file = archive_dir / f"{team}_injuries.csv"
        team_df.to_csv(team_file, index=False, encoding="utf-8-sig")

    combined = archive_dir / f"{season}_injuries_combined.csv"
    injuries[OUTPUT_COLUMNS].to_csv(combined, index=False, encoding="utf-8-sig")
    return archive_dir


def main() -> None:
    print(f"Building current {SEASON} injury reports...\n")

    injuries, source = load_current_injuries(SEASON)
    players = injuries["player_display_name"].nunique()
    teams_with_injuries = injuries["team"].nunique()

    print(f"  source: {source}")
    print(f"  {len(injuries):,} injury rows")
    print(f"  {players:,} players across {teams_with_injuries} teams with listings\n")

    archive_dir = export_injuries(injuries, SEASON)
    print(f"Saved per-team files + combined file in:\n  {archive_dir.resolve()}")
    print(f"  combined: {(archive_dir / f'{SEASON}_injuries_combined.csv').name}")
    print(f"  per team: {{TEAM}}_injuries.csv ({len(ALL_TEAMS)} teams)")


if __name__ == "__main__":
    main()
