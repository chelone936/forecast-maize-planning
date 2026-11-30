"""SEAS5 seasonal forecasts: download, daily values, leave-one-out correction."""

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from agrisage_data.met import write_met
from agrisage_data.site import ROOT, load_site

log = logging.getLogger(__name__)

# Short name -> CDS variable name.
VARIABLES = {
    "tp": "total_precipitation",
    "mx2t24": "maximum_2m_temperature_in_the_last_24_hours",
    "mn2t24": "minimum_2m_temperature_in_the_last_24_hours",
    "ssrd": "surface_solar_radiation_downwards",
}
# 1 September through 31 December is 122 days.
LEAD_HOURS = [str(h) for h in range(24, 122 * 24 + 1, 24)]


def grib_path(year: int, short: str) -> Path:
    return ROOT / "data" / "raw" / "seas5" / f"seas5_{year}_09_{short}.grib"


def system_table_path() -> Path:
    return ROOT / "data" / "processed" / "forecasts" / "seas5_systems.csv"


def daily_path(year: int) -> Path:
    return ROOT / "data" / "processed" / "forecasts" / f"seas5_{year}_daily.csv"


def corrected_path(year: int) -> Path:
    return ROOT / "data" / "processed" / "forecasts" / f"seas5_{year}_corrected.csv"


def summary_path(year: int) -> Path:
    return ROOT / "data" / "processed" / "forecasts" / f"seas5_{year}.json"


def running_to_daily(values) -> np.ndarray:
    """Accumulated fields are totals since the forecast start. First step stands."""
    values = np.asarray(values, dtype="float64")
    out = np.empty_like(values)
    out[0] = values[0]
    out[1:] = np.diff(values)
    return np.clip(out, 0, None)


def leave_one_out_scale(real: pd.Series, forecast: pd.DataFrame) -> pd.Series:
    """Rain multiplier for each year. Year Y is left out of both means.

    real: Oct–Dec total by year.
    forecast: Oct–Dec total by year (rows) and member (columns).
    The forecast mean is the member average, then the average of the other years.
    """
    factors = {}
    for year in real.index:
        others = real.index.difference([year])
        real_mean = float(real.loc[others].mean())
        forecast_mean = float(forecast.loc[others].mean(axis=1).mean())
        if forecast_mean == 0:
            raise ZeroDivisionError(f"Forecast Oct–Dec mean is 0 when correcting {year}")
        factors[year] = real_mean / forecast_mean
    return pd.Series(factors, name="scale")


def leave_one_out_offset(real: pd.Series, forecast: pd.Series) -> pd.Series:
    """Additive correction. Both series are yearly Oct–Dec means. Year Y is left out."""
    offsets = {}
    for year in real.index:
        others = real.index.difference([year])
        offsets[year] = float(real.loc[others].mean() - forecast.loc[others].mean())
    return pd.Series(offsets, name="offset")


def tercile_edges(real: pd.Series) -> pd.DataFrame:
    """Lower and upper tercile of real Oct–Dec totals, leaving out the target year."""
    rows = {}
    for year in real.index:
        others = real.drop(index=year)
        rows[year] = {
            "low": float(others.quantile(1 / 3, interpolation="linear")),
            "high": float(others.quantile(2 / 3, interpolation="linear")),
        }
    return pd.DataFrame.from_dict(rows, orient="index")


def chances(member_totals, low: float, high: float) -> dict:
    totals = np.asarray(member_totals, dtype="float64")
    dry = float(np.mean(totals <= low))
    wet = float(np.mean(totals > high))
    normal = float(np.mean((totals > low) & (totals <= high)))
    return {"chance_dry": dry, "chance_normal": normal, "chance_wet": wet}


def _record_system(year: int, short: str, system: str) -> None:
    path = system_table_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    row = pd.DataFrame([{"year": year, "variable": short, "system": system}])
    if path.exists():
        table = pd.read_csv(path)
        table = table[~((table["year"] == year) & (table["variable"] == short))]
        table = pd.concat([table, row], ignore_index=True)
    else:
        table = row
    table.to_csv(path, index=False)


def _grib_opens(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 1000:
        return False
    import xarray as xr

    try:
        ds = xr.open_dataset(path, engine="cfgrib", backend_kwargs={"indexpath": ""})
        ds.close()
        return True
    except Exception as exc:
        log.info("GRIB not readable yet (%s): %s", path.name, exc)
        return False


def cds_config_path() -> Path:
    return Path.home() / ".cdsapirc"


def require_cds_key() -> Path:
    path = cds_config_path()
    if not path.is_file():
        raise RuntimeError(
            f"SEAS5 was not downloaded. Create {path} with your Copernicus CDS key "
            "(do not commit it) and accept the licence for seasonal-original-single-levels."
        )
    return path


def download(year: int) -> None:
    """One CDS request per variable. System 51, then system 5 if 51 fails."""
    require_cds_key()
    import cdsapi

    client = cdsapi.Client()
    for short, cds_name in VARIABLES.items():
        target = grib_path(year, short)
        if _grib_opens(target):
            log.info("SEAS5 already complete: %s", target.name)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        errors = []
        saved = False
        for system in ("51", "5"):
            request = {
                "originating_centre": "ecmwf",
                "system": system,
                "variable": [cds_name],
                "year": [str(year)],
                "month": ["09"],
                "day": ["01"],
                "leadtime_hour": LEAD_HOURS,
                "area": [0, 36, -3, 39],
                "data_format": "grib",
            }
            log.info("Requesting SEAS5 %s %s system %s", year, short, system)
            try:
                client.retrieve("seasonal-original-single-levels", request, str(target))
            except Exception as exc:
                errors.append(f"system {system}: {exc}")
                log.warning("SEAS5 %s %s system %s failed: %s", year, short, system, exc)
                continue
            if _grib_opens(target):
                _record_system(year, short, system)
                saved = True
                break
            errors.append(f"system {system}: retrieve returned but {target.name} is not readable")
        if not saved:
            raise RuntimeError(f"SEAS5 download failed for {year} {short}.\n" + "\n".join(errors))


def _nearest(ds, lat, lon):
    lat_name = "latitude" if "latitude" in ds.coords else "lat"
    lon_name = "longitude" if "longitude" in ds.coords else "lon"
    return ds.sel({lat_name: lat, lon_name: lon}, method="nearest")


def _member_coord(ds) -> str:
    for name in ("number", "member", "realization"):
        if name in ds.coords or name in ds.dims:
            return name
    raise RuntimeError(f"No ensemble coordinate. dims={dict(ds.dims)} coords={list(ds.coords)}")


def to_daily(year: int, lat=None, lon=None) -> pd.DataFrame:
    """One row per date and member. Members kept: the first 25 ids, expecting 0–24."""
    import xarray as xr

    site = load_site()
    lat = site["lat"] if lat is None else lat
    lon = site["lon"] if lon is None else lon
    pieces = {}
    for short in VARIABLES:
        path = grib_path(year, short)
        ds = xr.open_dataset(path, engine="cfgrib", backend_kwargs={"indexpath": ""})
        try:
            log.info(
                "%s dims=%s coords=%s vars=%s",
                path.name,
                dict(ds.sizes),
                list(ds.coords),
                list(ds.data_vars),
            )
            ds = _nearest(ds, lat, lon)
            member_name = _member_coord(ds)
            members = list(np.asarray(ds[member_name].values).tolist())
            keep = members[:25]
            if keep != list(range(25)):
                log.info("Member ids are %s. Keeping the first 25: %s", members, keep)
            ds = ds.sel({member_name: keep})
            var = list(ds.data_vars)[0]
            data = ds[var]
            if "valid_time" not in data.coords:
                raise RuntimeError(f"No valid_time on {short}. coords={list(data.coords)}")
            # The value is the 24 h ending at valid_time, so the weather day is the day before.
            dates = pd.to_datetime(data["valid_time"].values) - pd.Timedelta(days=1)
            values = np.asarray(data.values, dtype="float64")
            # Shape is (member, step) after the point is selected. Say so if it is not.
            if values.ndim != 2:
                raise RuntimeError(f"{short} values have shape {values.shape}, expected (member, step)")
            if values.shape[0] != len(keep):
                values = values.T
            if short in {"tp", "ssrd"}:
                daily = np.vstack([running_to_daily(row) for row in values])
                if short == "tp":
                    daily = daily * 1000.0  # m -> mm
                else:
                    daily = daily / 1e6  # J/m^2 -> MJ/m^2
            else:
                daily = values - 273.15
            frame = pd.DataFrame(daily.T, columns=pd.Index(keep, name="member"))
            # valid_time may still depend on step only (same for every member).
            step_dates = pd.to_datetime(np.asarray(dates))
            if step_dates.ndim > 1:
                step_dates = step_dates[0]
            frame.index = pd.DatetimeIndex(step_dates, name="date")
            pieces[short] = frame
        finally:
            ds.close()

    frames = []
    names = {"tp": "rain", "mx2t24": "maxt", "mn2t24": "mint", "ssrd": "radn"}
    for short, name in names.items():
        long = pieces[short].melt(ignore_index=False, var_name="member", value_name=name).reset_index()
        frames.append(long.set_index(["date", "member"])[name])
    daily = pd.concat(frames, axis=1).reset_index()
    out = daily_path(year)
    out.parent.mkdir(parents=True, exist_ok=True)
    daily.to_csv(out, index=False)
    ond = daily[(daily["date"].dt.month >= 10) & (daily["rain"].notna())]
    totals = ond.groupby("member")["rain"].sum()
    log.info("SEAS5 %s Oct–Dec rain by member (mm):\n%s", year, totals.round(1).to_string())
    return daily


def _ond_mask(dates: pd.Series) -> pd.Series:
    return dates.dt.month.isin([10, 11, 12])


def seasonal_tables(daily: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Oct–Dec rain totals (year x member) and Oct–Dec means of maxt, mint, radn."""
    ond = daily.loc[_ond_mask(daily["date"])].copy()
    rain = ond.pivot_table(index=ond["date"].dt.year, columns="member", values="rain", aggfunc="sum")
    rain.index.name = "year"
    means = ond.groupby([ond["date"].dt.year, "member"])[["maxt", "mint", "radn"]].mean()
    return rain, means


def bias_correct(daily_by_year: dict[int, pd.DataFrame], real: pd.DataFrame) -> dict[int, pd.DataFrame]:
    """Correct every year using the other years only. real columns: rain, maxt, mint, radn."""
    pieces = []
    for year, frame in daily_by_year.items():
        part = frame.copy()
        part["date"] = pd.to_datetime(part["date"])
        part["year"] = year
        pieces.append(part)
    forecast = pd.concat(pieces, ignore_index=True)
    rain_totals, mean_by_member = seasonal_tables(forecast)

    real = real.sort_index()
    real_rain = {}
    real_means = {}
    for year in rain_totals.index:
        start = pd.Timestamp(int(year), 10, 1)
        end = pd.Timestamp(int(year), 12, 31)
        window = real.loc[start:end]
        real_rain[int(year)] = float(window["rain"].sum())
        real_means[int(year)] = window[["maxt", "mint", "radn"]].mean()
    real_rain = pd.Series(real_rain)
    real_means = pd.DataFrame(real_means).T

    scale = leave_one_out_scale(real_rain, rain_totals)
    # Member-average the forecast seasonal mean, then leave that year out.
    forecast_means = mean_by_member.groupby(level=0).mean()
    offsets = {col: leave_one_out_offset(real_means[col], forecast_means[col]) for col in ("maxt", "mint", "radn")}
    log.info("Leave-one-out rain scales:\n%s", scale.round(3).to_string())

    corrected = {}
    for year, frame in daily_by_year.items():
        out = frame.copy()
        out["rain"] = (out["rain"] * float(scale.loc[year])).clip(lower=0)
        for col in ("maxt", "mint", "radn"):
            out[col] = out[col] + float(offsets[col].loc[year])
        path = corrected_path(year)
        path.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(path, index=False)
        corrected[year] = out
    return corrected


def summary(year: int, real_ond: pd.Series, corrected: pd.DataFrame, system: str) -> dict:
    corrected = corrected.copy()
    corrected["date"] = pd.to_datetime(corrected["date"])
    ond = corrected.loc[corrected["date"].dt.month.isin([10, 11, 12])]
    totals = ond.groupby("member")["rain"].sum()
    edges = tercile_edges(real_ond).loc[year]
    probs = chances(totals, edges["low"], edges["high"])
    payload = {
        "year": int(year),
        "issued": f"{year}-09-01",
        "season": "Oct-Dec",
        "chance_dry": round(probs["chance_dry"], 4),
        "chance_normal": round(probs["chance_normal"], 4),
        "chance_wet": round(probs["chance_wet"], 4),
        "median_rain_mm": round(float(totals.median()), 1),
        "members": int(totals.shape[0]),
        "system": system,
        "source": "seas5",
    }
    # Rounding can make the three chances miss 1 by a tiny amount. Put the remainder on normal.
    gap = round(1 - (payload["chance_dry"] + payload["chance_normal"] + payload["chance_wet"]), 4)
    payload["chance_normal"] = round(payload["chance_normal"] + gap, 4)
    path = summary_path(year)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def stitch_member(real: pd.DataFrame, member: pd.DataFrame, year: int) -> pd.DataFrame:
    """Observed weather through 31 August, then this corrected member through 31 December."""
    observed = real.loc[pd.Timestamp(year, 1, 1):pd.Timestamp(year, 8, 31), ["radn", "maxt", "mint", "rain"]]
    forecast = member.loc[pd.Timestamp(year, 9, 1):pd.Timestamp(year, 12, 31), ["radn", "maxt", "mint", "rain"]]
    combined = pd.concat([observed, forecast]).sort_index()
    expected = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    missing = expected.difference(combined.index)
    if len(missing):
        raise RuntimeError(f"Member weather for {year} is missing {len(missing)} days, first {list(missing[:5])}")
    return combined


def member_met_files(year: int, real: pd.DataFrame, corrected: pd.DataFrame, lat: float) -> list[Path]:
    corrected = corrected.copy()
    corrected["date"] = pd.to_datetime(corrected["date"])
    folder = ROOT / "data" / "processed" / "met" / "seas5" / str(year)
    paths = []
    for member, frame in corrected.groupby("member"):
        frame = frame.set_index("date").sort_index()
        stitched = stitch_member(real, frame, year)
        path = folder / f"member_{int(member):02d}.met"
        write_met(stitched, path, lat)
        paths.append(path)
    log.info("Wrote %d member weather files in %s", len(paths), folder)
    return paths


def system_for(year: int) -> str:
    path = system_table_path()
    if not path.exists():
        return ""
    table = pd.read_csv(path)
    used = sorted(set(table.loc[table["year"] == year, "system"].astype(str)))
    return ",".join(used)
