"""NFL schedules (Lee Sharpe's games.csv), replacing nfl_data_py.import_schedules.

nfl_data_py (archived) downloads http://www.habitatring.com/games.csv, which
returns 404 since late 2026. nflverse publishes the same file on GitHub.
"""

from __future__ import annotations

import win_ssl  # noqa: F401 — must run before pandas HTTPS downloads

import pandas as pd

SCHEDULES_URL = "https://github.com/nflverse/nfldata/raw/master/data/games.csv"


def import_schedules(years) -> pd.DataFrame:
    """Same contract as nfl_data_py.import_schedules: every game for the given seasons."""
    if not isinstance(years, (list, range)):
        raise ValueError("Input must be list or range.")
    if min(years) < 1999:
        raise ValueError("Data not available before 1999.")
    schedules = pd.read_csv(SCHEDULES_URL)
    return schedules[schedules["season"].isin(years)]
