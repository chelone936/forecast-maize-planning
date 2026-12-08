"""Write APSIM .met weather files."""

from pathlib import Path

import pandas as pd


def fill_short_gaps(df: pd.DataFrame, limit: int = 3) -> pd.DataFrame:
    """Fill interior holes of at most `limit` days. Raise if anything is still missing.

    pandas' own limit counts from each side, so a limit of 3 would quietly fill
    a 6-day hole. The run length is checked here instead.
    """
    missing_day = df.isna().any(axis=1).to_numpy()
    blocked = pd.Series(False, index=df.index)
    start = 0
    count = len(df)
    while start < count:
        if not missing_day[start]:
            start += 1
            continue
        stop = start
        while stop < count and missing_day[stop]:
            stop += 1
        interior = start > 0 and stop < count
        if not (interior and (stop - start) <= limit):
            blocked.iloc[start:stop] = True
        start = stop
    filled = df.interpolate(method="time", limit_direction="both")
    filled.loc[blocked, :] = pd.NA
    still = filled.index[filled.isna().any(axis=1)]
    if len(still):
        sample = ", ".join(str(day.date()) for day in still[:12])
        raise RuntimeError(
            f"{len(still)} days still missing after filling gaps of up to {limit} days. First dates: {sample}"
        )
    return filled


def tav_amp(df: pd.DataFrame) -> tuple[float, float]:
    """tav is the mean of the 12 monthly mean temperatures.

    Monthly mean temperature is the mean of (maxt + mint) / 2 for that
    calendar month, across every year in df. amp is the highest monthly
    mean minus the lowest.
    """
    tmean = (df["maxt"] + df["mint"]) / 2
    monthly = tmean.groupby(tmean.index.month).mean()
    return float(monthly.mean()), float(monthly.max() - monthly.min())


def write_met(df: pd.DataFrame, path, lat: float) -> tuple[float, float]:
    df = df.sort_index().astype(float).round(3)
    tav, amp = tav_amp(df)
    lines = [
        "[weather.met.weather]",
        f"latitude = {lat} (DECIMAL DEGREES)",
        f"tav = {tav:.3f} (oC)",
        f"amp = {amp:.3f} (oC)",
        "",
        "year day radn maxt mint rain",
        "() () (MJ/m^2) (oC) (oC) (mm)",
    ]
    for date, row in df.iterrows():
        lines.append(
            f"{date.year} {int(date.day_of_year)} "
            f"{row.radn:.3f} {row.maxt:.3f} {row.mint:.3f} {row.rain:.3f}"
        )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tav, amp
