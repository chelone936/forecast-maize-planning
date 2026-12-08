"""Station-corrected POWER weather. One entry point so raw and corrected series are not mixed."""

import re
from pathlib import Path

import pandas as pd

from agrisage_data.site import ROOT
from agrisage_data.station import read_met

VARIABLES = ("radn", "maxt", "mint")


def _power_files():
    folder = ROOT / "data" / "raw" / "power"
    return tuple(sorted(folder.glob("katumani_power_*.csv"))) if folder.is_dir() else ()
# Offsets are fit on these years only. They are not study years.
OFFSET_START = pd.Timestamp("1986-01-01")
OFFSET_END = pd.Timestamp("1988-12-31")


def _as_range(start, end) -> tuple[pd.Timestamp, pd.Timestamp]:
    if isinstance(start, pd.Timestamp):
        start_ts = start
    elif isinstance(start, str):
        start_ts = pd.Timestamp(start)
    elif int(start) < 10000:
        start_ts = pd.Timestamp(int(start), 1, 1)
    else:
        start_ts = pd.Timestamp(start)
    if isinstance(end, pd.Timestamp):
        end_ts = end
    elif isinstance(end, str):
        end_ts = pd.Timestamp(end)
    elif int(end) < 10000:
        end_ts = pd.Timestamp(int(end), 12, 31)
    else:
        end_ts = pd.Timestamp(end)
    return start_ts, end_ts


def _read_power(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    frames = []
    for path in _power_files():
        if not path.exists():
            continue
        frame = pd.read_csv(path, parse_dates=["date"], index_col="date")
        frames.append(frame)
    if not frames:
        raise FileNotFoundError("No NASA POWER file is on disk.")
    power = pd.concat(frames).sort_index()
    power = power[~power.index.duplicated(keep="last")]
    expected = pd.date_range(start, end, freq="D")
    power = power.reindex(expected)
    missing = power.index[power[list(VARIABLES)].isna().any(axis=1)]
    if len(missing):
        sample = ", ".join(str(day.date()) for day in missing[:8])
        raise FileNotFoundError(
            f"POWER on disk is missing {len(missing)} days between {start.date()} and {end.date()}. First dates: {sample}"
        )
    power.index.name = "date"
    return power


def _read_chirps(index: pd.DatetimeIndex) -> pd.Series:
    folder = ROOT / "data" / "raw" / "chirps"
    frames = []
    if folder.is_dir():
        for path in sorted(folder.glob("katumani_chirps_*_p05.csv")):
            if re.fullmatch(r"katumani_chirps_\d{4}_p05\.csv", path.name) is None:
                continue
            frames.append(pd.read_csv(path, parse_dates=["date"], index_col="date")["rain"])
        gee = folder / "gee"
        if gee.is_dir():
            for path in sorted(gee.glob("chirps_*.csv")):
                if not re.fullmatch(r"chirps_\d{4}\.csv", path.name):
                    continue
                frames.append(pd.read_csv(path, parse_dates=["date"], index_col="date")["rain"])
    if not frames:
        return pd.Series(pd.NA, index=index, name="rain", dtype="Float64")
    rain = pd.concat(frames).sort_index()
    rain = rain[~rain.index.duplicated(keep="last")]
    return rain.reindex(index).rename("rain")


def month_offsets() -> pd.DataFrame:
    """Mean station minus POWER by calendar month, 1986–1988 shared days.

    Also the standard deviation of the daily differences (sample, ddof=1) and the day count.
    """
    power = _read_power(OFFSET_START, OFFSET_END)[list(VARIABLES)]
    station = read_met(ROOT / "data" / "raw" / "apsim" / "KATUMANI.MET")
    both = power.join(station[list(VARIABLES)].rename(columns={name: f"{name}_station" for name in VARIABLES}))
    both = both.dropna()
    rows = []
    for month in range(1, 13):
        block = both[both.index.month == month]
        row = {"month": month, "days": len(block)}
        for name in VARIABLES:
            diff = block[f"{name}_station"] - block[name]
            row[name] = float(diff.mean())
            row[f"{name}_sd"] = float(diff.std(ddof=1))
        rows.append(row)
    return pd.DataFrame(rows).set_index("month")


def real_weather(start, end, corrected: bool = True) -> pd.DataFrame:
    """POWER radiation and temperature, plus CHIRPS rain where a point file already exists.

    corrected=True adds the 1986–1988 monthly station offsets. corrected=False leaves POWER raw.
    """
    start, end = _as_range(start, end)
    power = _read_power(start, end)
    weather = power[list(VARIABLES)].copy()
    if corrected:
        offsets = month_offsets()
        for name in VARIABLES:
            weather[name] = weather[name] + weather.index.month.map(offsets[name])
    weather["rain"] = _read_chirps(weather.index).to_numpy()
    weather.index.name = "date"
    return weather
