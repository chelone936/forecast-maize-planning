"""Read APSIM .met weather files."""

from pathlib import Path

import pandas as pd

# The Katumani file's units line is shifted one column. Data order is still
# year, day, radn (MJ/m^2/day), maxt (C), mint (C), rain (mm). Day is day-of-year.
COLUMNS = ["radn", "maxt", "mint", "rain"]
HEADER = ["year", "day", "radn", "maxt", "mint", "rain"]


def read_met(path) -> pd.DataFrame:
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.split()[:6] == HEADER:
            start = i + 1
            break
    if start is None:
        raise ValueError(f"No year/day/radn/maxt/mint/rain header in {path}")

    rows = []
    for line in lines[start:]:
        parts = line.split()
        if len(parts) < 6 or not (len(parts[0]) == 4 and parts[0].isdigit()):
            continue
        year = int(parts[0])
        day = int(parts[1])
        rows.append((year, day, *(float(p) for p in parts[2:6])))

    df = pd.DataFrame(rows, columns=["year", "day", *COLUMNS])
    dates = pd.to_datetime(
        df["year"].astype(str) + df["day"].astype(str).str.zfill(3),
        format="%Y%j",
    )
    df = df.drop(columns=["year", "day"])
    df.index = pd.DatetimeIndex(dates, name="date")
    return df
