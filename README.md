# NFL Data Pipeline

Python scripts that pull NFL stats and betting context into Excel-friendly CSVs under `archive/`.

Most boxscore builds use [nflverse](https://github.com/nflverse/nflverse-data) parquet releases. Matchups and injuries scrape VegasInsider / ESPN when needed (Edge + Selenium).

## Setup

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
```

Or install dependencies from `pyproject.toml` into an existing venv. Requires **Python 3.13+**, and **Microsoft Edge** for scrapers that use Selenium (`matchups.py`, `build_injuries.py`).

On Windows, import `win_ssl` (or run scripts that already import it) so HTTPS downloads work when antivirus SSL inspection is enabled.

## Season configuration

Almost every build script has a top-level constant:

```python
SEASON = 2026
```

Change that value (and save the file) before running if you want a different season. Week-specific scripts also accept `--season` / `--week` CLI flags.

## Archive layout

Outputs land under `archive/{season}/`:

| Folder | Typical files |
|--------|----------------|
| `defense/` | `week_XX_defense_boxscore.csv`, `{season}_defense_combined.csv`, optional `week_XX_defense_combined.csv` |
| `offense/` | `week_XX_offense_boxscore.csv`, `{season}_offense_combined.csv` |
| `special_teams/` | `week_XX_special_teams_boxscore.csv`, `{season}_special_teams_combined.csv` |
| `team/` | `week_XX_team_boxscore.csv`, `{season}_team_combined.csv` |
| `schedule/` | `{season}_team_schedules.csv` |
| `injuries/` | `{TEAM}_injuries.csv`, `{season}_injuries_combined.csv` |

Project-root scrapes:

| File | Script |
|------|--------|
| `matchup_data.csv` | `matchups.py` |

Combined files add schedule context (`gameday`, `weekday`, `gametime`, etc.) where applicable.

## CLI commands

Run all of these from the project root with the venv Python:

```powershell
.\.venv\Scripts\python.exe <script>.py
```

### Full-season player / team boxscores

Each **build** downloads nflverse data, writes weekly CSVs, then runs its **concat** (except where noted).

```powershell
# Defense (player) — weekly files + season combined
.\.venv\Scripts\python.exe build_defense_boxscores.py

# Offense (player) — weekly files + season combined
.\.venv\Scripts\python.exe build_offense_boxscores.py

# Special teams (player) — weekly files + season combined
.\.venv\Scripts\python.exe build_special_teams_boxscores.py

# Team boxscores — weekly files + season combined
.\.venv\Scripts\python.exe build_team_boxscores.py
```

Run concat alone if weekly CSVs already exist:

```powershell
.\.venv\Scripts\python.exe concat_defense_boxscores.py
.\.venv\Scripts\python.exe concat_offense_boxscores.py
.\.venv\Scripts\python.exe concat_special_teams_boxscores.py
.\.venv\Scripts\python.exe concat_team_boxscores.py
```

### Single-week boxscores

Each week script writes **only** that week’s files (does not overwrite other weeks or the season `{season}_*_combined.csv`). Default `WEEK` is `3`. Add `--skip-concat` to write the weekly file and skip the week concat. Replace `3` with the week you want.

Run all four for one week:

```powershell
.\.venv\Scripts\python.exe build_defense_week_boxscores.py --week 3
.\.venv\Scripts\python.exe build_offense_week_boxscores.py --week 3
.\.venv\Scripts\python.exe build_special_teams_week_boxscores.py --week 3
.\.venv\Scripts\python.exe build_team_week_boxscores.py --week 3
```

Week concat alone (all teams for that week, with game dates):

```powershell
.\.venv\Scripts\python.exe concat_defense_week_boxscores.py --week 3
.\.venv\Scripts\python.exe concat_offense_week_boxscores.py --week 3
.\.venv\Scripts\python.exe concat_special_teams_week_boxscores.py --week 3
.\.venv\Scripts\python.exe concat_team_week_boxscores.py --week 3
```

Outputs:

- `archive/{season}/defense/week_XX_defense_boxscore.csv` and `week_XX_defense_combined.csv`
- `archive/{season}/offense/week_XX_offense_boxscore.csv` and `week_XX_offense_combined.csv`
- `archive/{season}/special_teams/week_XX_special_teams_boxscore.csv` and `week_XX_special_teams_combined.csv`
- `archive/{season}/team/week_XX_team_boxscore.csv` and `week_XX_team_combined.csv`

Team week ratings use any earlier `week_XX_team_boxscore.csv` files already in the archive so the last-4-game window can include prior weeks. Those earlier files are read only.

### Team schedules

Per-team schedule rows with spreads, totals, `over_under`, and `ats` (Covered / Not Covered / Push):

```powershell
.\.venv\Scripts\python.exe build_team_schedules.py
```

Output: `archive/{season}/schedule/{season}_team_schedules.csv`

### Injuries (current board)

Prefers ESPN (`https://www.espn.com/nfl/injuries`) via Edge/Selenium; falls back to VegasInsider, then latest nflverse week if coverage is thin.

```powershell
.\.venv\Scripts\python.exe build_injuries.py
```

Outputs:

- `archive/{season}/injuries/{TEAM}_injuries.csv` (one file per team; may be header-only if healthy)
- `archive/{season}/injuries/{season}_injuries_combined.csv`

Edit `SEASON` at the top of `build_injuries.py` for a different year.

### Matchups / odds scrape

Scrapes VegasInsider matchups (`https://www.vegasinsider.com/nfl/matchups/`) into `matchup_data.csv`.

```powershell
.\.venv\Scripts\python.exe matchups.py --week 10
```

`--week N` scrapes regular-season week N (`--season` defaults to the year in `WEEK_PARAM`). Matchups are the upcoming slate, so after week 9 is final, scrape week 10. FootballUpdater's Python Runner passes the week for you.

Without `--week`, the script uses `WEEK_PARAM` in `matchups.py`:

```python
WEEK_PARAM = ""            # current/upcoming week on the page
WEEK_PARAM = "2026-reg-3"  # explicit week (pre/reg/post supported)
```

Columns include `week`, `week_label`, `season`, `date`, `time`, team names/codes, spreads, and total.

### Smoke test (`nfl_data_py`)

```powershell
.\.venv\Scripts\python.exe main.py
```

Loads a sample schedule / weekly / PBP pull for the `SEASON` set in `main.py` (sanity check only; does not write archive CSVs).

## Suggested weekly refresh order

1. `build_team_schedules.py` — scores, lines, ATS / O-U  
2. `build_defense_boxscores.py` (or `build_defense_week_boxscores.py --week N` for one week)
3. `build_offense_boxscores.py` (or `build_offense_week_boxscores.py --week N`)
4. `build_special_teams_boxscores.py` (or `build_special_teams_week_boxscores.py --week N`)
5. `build_team_boxscores.py` (or `build_team_week_boxscores.py --week N`)
6. `build_injuries.py`
7. `matchups.py --week N+1` — upcoming slate  

Each step is run on its own; no script starts another dataset's build.

## Notes

- **Idempotent overwrites**: re-running a build replaces the files it owns for that season/week.
- **Week availability**: nflverse uploads lag live games; a week file only appears once that week exists in the parquet.
- **Build → concat**: each build script runs its own concat partner (same dataset) to write the combined file. No script starts a different dataset's build.
- **Download timeout**: `win_ssl.py` sets a 120-second socket timeout, so a download that receives nothing for 2 minutes fails instead of hanging. A large download that keeps receiving data is not affected.
- **Scrapers**: Edge must be installed and Selenium Manager must be able to fetch a matching driver. ESPN may show a brief browser window while clearing bot checks.
- **Excel**: CSVs use `utf-8-sig` so Excel opens them cleanly. Combined files are meant to be filtered/sorted by `gameday`, `team`, or `player_display_name`.
