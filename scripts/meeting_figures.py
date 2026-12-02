"""Figures for the supervisor meeting. Labels only: units, sources, and dates."""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from agrisage_data.seas5 import combined_grib_path, grib_path, metres_to_mm_per_day, saved_grib
from agrisage_data.sentinel import cloud_counts_by_year
from agrisage_data.site import ROOT, load_site

SEASONS = list(range(2017, 2026))
S2_SOURCE = "Sentinel-2 NDVI, COPERNICUS/S2_SR_HARMONIZED, Earth Engine"
S1_SOURCE = "Sentinel-1 VH, COPERNICUS/S1_GRD, ascending, Earth Engine"
CHIRPS_SOURCE = "CHIRPS daily rain, UCSB-CHG/CHIRPS/DAILY, Earth Engine"
SEAS5_SOURCE = "SEAS5 total precipitation, ECMWF, issued 1 September, first 25 members"


def season_rows(frame: pd.DataFrame, year: int) -> pd.DataFrame:
    dates = pd.to_datetime(frame["date"])
    keep = dates.dt.year.eq(year) & dates.dt.month.isin([10, 11, 12])
    return frame.loc[keep].copy()


def scene_table(counts: list[dict], s2: pd.DataFrame) -> pd.DataFrame:
    """Kept Oct-Dec scenes, plus the calendar-year cloud counts.

    Dropped images were saved as a year total. Their dates were not saved, so the
    dropped count is the calendar year, not the October-December season.
    """
    by_year = {int(row["year"]): row for row in counts}
    rows = []
    dates = pd.to_datetime(s2["date"])
    for year in SEASONS:
        season = dates.dt.year.eq(year) & dates.dt.month.isin([10, 11, 12])
        count = by_year.get(year, {})
        rows.append({
            "season": year,
            "kept_scenes_oct_dec": int(season.sum()),
            "kept_dates_oct_dec": int(dates[season].nunique()),
            "calendar_year_seen": count.get("images_seen", ""),
            "calendar_year_kept": count.get("images_kept", ""),
            "calendar_year_dropped": count.get("images_dropped", ""),
            "dropped_scope": "calendar year; dropped image dates were not saved",
        })
    return pd.DataFrame(rows)


def _style_time(axis):
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    axis.grid(True, axis="y", linewidth=0.4, alpha=0.5)


def plot_season(year: int, s2: pd.DataFrame, s1: pd.DataFrame, rain: pd.DataFrame, dest: Path) -> None:
    ndvi = season_rows(s2, year)
    vh = season_rows(s1, year)
    season_rain = rain.loc[f"{year}-10-01":f"{year}-12-31"]
    figure, (satellite, bars) = plt.subplots(2, 1, sharex=True, figsize=(9, 6.2), gridspec_kw={"height_ratios": [2, 1]})
    left = satellite
    left.plot(pd.to_datetime(ndvi["date"]), ndvi["ndvi"], "o", ms=3.5, color="#1b7f4e", label="NDVI")
    left.set_ylabel("NDVI")
    left.set_ylim(-0.2, 1.0)
    right = left.twinx()
    right.plot(pd.to_datetime(vh["date"]), vh["vh_db"], "s", ms=3.5, color="#1f4e79", label="VH (dB)")
    right.set_ylabel("VH (dB)")
    left.set_title(f"Katumani short rains {year} (1 Oct–31 Dec {year})")
    left.legend(loc="upper left", frameon=False)
    right.legend(loc="upper right", frameon=False)
    _style_time(left)
    bars.bar(season_rain.index, season_rain["rain"], width=0.8, color="#4c78a8")
    bars.set_ylabel("Rain (mm/day)")
    bars.set_xlabel("Date")
    _style_time(bars)
    figure.text(0.01, 0.012, f"{S2_SOURCE}.\n{S1_SOURCE}.\n{CHIRPS_SOURCE}.", fontsize=7, ha="left", va="bottom")
    figure.tight_layout(rect=(0, 0.09, 1, 1))
    figure.savefig(dest, dpi=120)
    plt.close(figure)


def _member_rain_from_grib(path: Path, lat: float, lon: float) -> pd.DataFrame:
    import xarray as xr

    ds = xr.open_dataset(path, engine="cfgrib", backend_kwargs={"indexpath": ""})
    try:
        lat_name = "latitude" if "latitude" in ds.coords else "lat"
        lon_name = "longitude" if "longitude" in ds.coords else "lon"
        point = ds.sel({lat_name: lat, lon_name: lon}, method="nearest")
        members = [int(value) for value in np.asarray(point["number"].values).tolist()][:25]
        point = point.sel(number=members)
        values = np.asarray(point["tp"].values, dtype="float64")
        if values.shape[0] != len(members):
            values = values.T
        daily = np.vstack([metres_to_mm_per_day(row) for row in values])
        dates = pd.to_datetime(point["valid_time"].values) - pd.Timedelta(days=1)
        frame = pd.DataFrame(daily.T, columns=members)
        frame.index = pd.DatetimeIndex(dates, name="date")
        return frame
    finally:
        ds.close()


def seas5_years_on_disk() -> list[tuple[int, Path]]:
    found = []
    for year in list(SEASONS) + [2026]:
        combined = combined_grib_path(year)
        if saved_grib(combined):
            found.append((year, combined))
            continue
        single = grib_path(year, "tp")
        if saved_grib(single):
            found.append((year, single))
    return found


def plot_seas5(rain_by_year: dict[int, pd.DataFrame], chirps: dict[int, pd.Series], dest: Path) -> None:
    years = sorted(rain_by_year)
    if not years:
        return
    figure, axes = plt.subplots(len(years), 1, figsize=(9, 3.2 * len(years)), squeeze=False, sharex=False)
    missing = [year for year in SEASONS if year not in rain_by_year]
    title = "SEAS5 October–December rain"
    if missing:
        title += f". Years on disk: {', '.join(str(year) for year in years)}. Not downloaded: {', '.join(str(year) for year in missing)}."
    figure.suptitle(title, fontsize=10)
    for axis, year in zip(axes[:, 0], years):
        frame = rain_by_year[year]
        ond = frame.loc[(frame.index.month >= 10) & (frame.index.month <= 12) & (frame.index.year == year)]
        median = ond.median(axis=1)
        low = ond.quantile(0.10, axis=1)
        high = ond.quantile(0.90, axis=1)
        axis.fill_between(ond.index, low, high, color="#f2c14e", label="SEAS5 10th–90th percentile (mm/day)")
        axis.plot(ond.index, median, color="#c47b00", label="SEAS5 median (mm/day)")
        observed = chirps[year].loc[f"{year}-10-01":f"{year}-12-31"]
        axis.plot(observed.index, observed, color="#4c78a8", linewidth=1, label="CHIRPS (mm/day)")
        axis.set_ylabel("Rain (mm/day)")
        axis.set_title(f"{year} (1 Oct–31 Dec)")
        axis.legend(frameon=False, fontsize=8)
        _style_time(axis)
    axes[-1, 0].set_xlabel("Date")
    figure.text(0.01, 0.008, f"{SEAS5_SOURCE}.\n{CHIRPS_SOURCE}.", fontsize=7, ha="left", va="bottom")
    figure.tight_layout(rect=(0, 0.07, 1, 0.94))
    figure.savefig(dest, dpi=120)
    plt.close(figure)


def main() -> int:
    out = ROOT / "outputs" / "meeting"
    out.mkdir(parents=True, exist_ok=True)
    processed = ROOT / "data" / "processed" / "sentinel"
    s2 = pd.read_csv(next(processed.glob("s2_ndvi_*.csv")), parse_dates=["date"])
    s1 = pd.read_csv(next(processed.glob("s1_backscatter_*.csv")), parse_dates=["date"])
    table = scene_table(cloud_counts_by_year(ROOT / "data" / "raw" / "sentinel"), s2)
    table_path = out / "sentinel2_scenes_by_season.csv"
    table.to_csv(table_path, index=False)
    chirps = {}
    for year in SEASONS:
        frame = pd.read_csv(ROOT / "data" / "raw" / "chirps" / "gee" / f"chirps_{year}.csv", parse_dates=["date"], index_col="date")
        chirps[year] = frame["rain"]
        plot_season(year, s2, s1, frame, out / f"short_rains_{year}.png")
    site = load_site()
    rain_by_year = {}
    for year, path in seas5_years_on_disk():
        if year not in chirps:
            continue
        rain_by_year[year] = _member_rain_from_grib(path, float(site["lat"]), float(site["lon"]))
    if rain_by_year:
        plot_seas5(rain_by_year, chirps, out / "seas5_ond_rain.png")
    print(f"Wrote {table_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
