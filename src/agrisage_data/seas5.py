"""SEAS5 seasonal forecasts: download, daily values, leave-one-out correction."""

import json
import logging
import re
import time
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
DATASET = "seasonal-original-single-levels"
# A finished file is kept once it is at least this large. A restart must not request it again.
MIN_GRIB_BYTES = 1000
EVALUATION_YEARS = list(range(2017, 2026)) + [2026]


def grib_path(year: int, short: str) -> Path:
    return ROOT / "data" / "raw" / "seas5" / f"seas5_{year}_09_{short}.grib"


def combined_grib_path(year: int, folder: Path | None = None) -> Path:
    folder = folder or (ROOT / "data" / "raw" / "seas5")
    return Path(folder) / f"seas5_{year}_09.grib"


def requests_path(folder: Path | None = None) -> Path:
    folder = folder or (ROOT / "data" / "raw" / "seas5")
    return Path(folder) / "requests.json"


def katumani_area(site: dict | None = None) -> list[float]:
    """North, west, south, east. One degree across, centred on the site."""
    site = load_site() if site is None else site
    lat = float(site["lat"])
    lon = float(site["lon"])
    return [round(lat + 0.5, 2), round(lon - 0.5, 2), round(lat - 0.5, 2), round(lon + 0.5, 2)]


def combined_request(year: int, system: str = "51", area: list[float] | None = None) -> dict:
    """Rain, maximum temperature, minimum temperature, and radiation in one request."""
    return {
        "originating_centre": "ecmwf",
        "system": system,
        "variable": list(VARIABLES.values()),
        "year": [str(year)],
        "month": ["09"],
        "day": ["01"],
        "leadtime_hour": LEAD_HOURS,
        "area": list(area or katumani_area()),
        "data_format": "grib",
    }


def saved_grib(path: Path) -> bool:
    return path.is_file() and path.stat().st_size >= MIN_GRIB_BYTES


def metres_to_mm_per_day(accumulated_metres) -> np.ndarray:
    """Seasonal total precipitation is metres since the forecast start. Daily rain is mm."""
    return running_to_daily(accumulated_metres) * 1000.0


def kelvin_to_celsius(kelvin) -> np.ndarray:
    return np.asarray(kelvin, dtype="float64") - 273.15


def joules_to_mj_per_day(accumulated_joules) -> np.ndarray:
    """Radiation is joules per square metre since the forecast start. Daily radiation is MJ."""
    return running_to_daily(accumulated_joules) / 1e6


def issue_date_problem(times, year: int) -> str | None:
    stamps = pd.to_datetime(np.atleast_1d(np.asarray(times)))
    if len(stamps) == 0:
        return "no issue date"
    expected = pd.Timestamp(int(year), 9, 1)
    bad = [stamp for stamp in stamps if pd.Timestamp(stamp).normalize() != expected]
    if bad:
        found = pd.Timestamp(bad[0]).date()
        return f"issue date {found} is not {expected.date()}"
    return None


def coverage_and_units(frame: pd.DataFrame, year: int, members: int = 25) -> list[str]:
    """October–December days, member count, and the converted units."""
    problems = []
    dates = pd.to_datetime(frame["date"])
    expected = pd.date_range(f"{int(year)}-10-01", f"{int(year)}-12-31", freq="D")
    present = set(dates.dt.normalize())
    missing = [day for day in expected if day not in present]
    if missing:
        problems.append(f"missing {len(missing)} October-December days, first {missing[0].date()}")
    found = int(frame["member"].nunique())
    if found < members:
        problems.append(f"{found} members, expected {members}")
    rain = pd.to_numeric(frame["rain"], errors="coerce")
    if rain.notna().any() and float(rain.max()) > 0 and float(rain.max()) < 1:
        problems.append(f"rain max {float(rain.max())} looks like metres, not mm/day")
    if rain.notna().any() and float(rain.max()) > 400:
        problems.append(f"rain max {float(rain.max())} is too large for mm/day")
    if "maxt" in frame.columns:
        maxt = pd.to_numeric(frame["maxt"], errors="coerce")
        if maxt.notna().any() and float(maxt.median()) > 100:
            problems.append("temperature looks like kelvin, not celsius")
    if "radn" in frame.columns:
        radn = pd.to_numeric(frame["radn"], errors="coerce")
        if radn.notna().any() and float(radn.median()) > 80:
            problems.append("radiation looks like joules, not MJ/m2/day")
    return problems


def public_error(exc: BaseException) -> str:
    text = re.sub(r"(key|token|api_key)=[^&\s]+", r"\1=REDACTED", str(exc), flags=re.IGNORECASE)
    return text[:500]


def load_request_state(path: Path) -> dict:
    if not path.exists():
        return {"requests": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_request_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _latest_request(state: dict, year: int) -> dict | None:
    rows = [row for row in state["requests"] if int(row["year"]) == int(year)]
    return rows[-1] if rows else None


def _mark_downloaded(state: dict, year: int, target: Path) -> None:
    row = _latest_request(state, year)
    if row is None:
        state["requests"].append({
            "year": int(year),
            "request_id": "",
            "system": "",
            "status": "downloaded",
            "target": target.name,
            "error": "",
            "check": [],
        })
        return
    row["status"] = "downloaded"
    row["target"] = target.name


def _queue_limited(text: str) -> bool:
    low = (text or "").lower()
    return "queued request" in low or "sequentially" in low or "maximum number" in low


def _job_error(remote) -> str:
    message = getattr(remote, "error_message", None)
    if callable(message):
        return str(message() or "")
    try:
        remote._make_results(wait=False)
    except Exception as exc:
        return public_error(exc)
    return ""


def sync_year(client, state: dict, year: int, folder: Path, area: list[float], submit: bool = True) -> str:
    """Download a finished request, or submit the year if it has no open request.

    A file that is already on disk is not requested again.
    """
    folder = Path(folder)
    target = combined_grib_path(year, folder)
    if saved_grib(target):
        _mark_downloaded(state, year, target)
        return "downloaded"
    last = _latest_request(state, year)
    if last and last.get("request_id") and last["status"] not in {"failed", "rejected"}:
        remote = client.get_remote(last["request_id"])
        status = str(remote.status)
        last["status"] = status
        if status == "successful":
            part = target.with_name(target.name + ".part")
            remote.download(str(part))
            if not saved_grib(part):
                last["status"] = "failed"
                last["error"] = f"download for {year} was smaller than {MIN_GRIB_BYTES} bytes"
                return "failed"
            part.replace(target)
            last["status"] = "downloaded"
            return "downloaded"
        if status in {"failed", "rejected"}:
            last["error"] = _job_error(remote) or status
        else:
            return status
    if last and last["status"] in {"failed", "rejected"} and last.get("request_id") and last.get("error") in {"", "failed", "rejected"}:
        last["error"] = _job_error(client.get_remote(last["request_id"])) or last["status"]
    if last and last["status"] in {"failed", "rejected"} and not _queue_limited(last.get("error", "")) and last.get("system") == "5":
        return "failed"
    if not submit:
        # A queue rejection still has to be sent later. Counting it as failed ended the run.
        if last and _queue_limited(last.get("error", "")):
            return "waiting"
        return "failed" if last and last["status"] in {"failed", "rejected"} else (last["status"] if last else "missing")
    if last and _queue_limited(last.get("error", "")):
        system = "51"
    elif last and last.get("system") == "51" and last["status"] in {"failed", "rejected"}:
        system = "5"
    else:
        system = "51"
    remote = client.submit(DATASET, combined_request(year, system, area))
    state["requests"].append({
        "year": int(year),
        "request_id": remote.request_id,
        "system": system,
        "status": "submitted",
        "target": target.name,
        "error": "",
        "check": [],
    })
    return "submitted"


def tally(state: dict, years: list[int]) -> dict[int, str]:
    """Latest status of each year. A year with no row is missing."""
    found = {}
    for year in years:
        row = _latest_request(state, int(year))
        found[int(year)] = "missing" if row is None else str(row["status"])
    return found


def _in_progress(row: dict | None) -> bool:
    return bool(row and row.get("request_id") and row.get("status") not in {"failed", "rejected", "downloaded"})


def run_queue(client, years: list[int], folder: Path, area: list[float] | None = None, pause: float = 120, once: bool = False, checker=None, one_at_a_time: bool = False) -> dict:
    """Submit missing years, then collect finished files. Safe to run again."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    area = list(area or katumani_area())
    path = requests_path(folder)
    while True:
        state = load_request_state(path)
        counts = {"submitted": 0, "downloaded": 0, "failed": 0, "waiting": 0}
        busy = any(_in_progress(_latest_request(state, int(year))) for year in years)
        submitted_now = 0
        for year in years:
            row = _latest_request(state, int(year))
            may_submit = not one_at_a_time or (not busy and submitted_now == 0)
            try:
                status = sync_year(client, state, int(year), folder, area, submit=may_submit or _in_progress(row))
            except Exception as exc:
                message = public_error(exc)
                row = _latest_request(state, year)
                if row and row.get("request_id"):
                    # Keep the id. A dropped connection must not forget a finished job.
                    row["error"] = message
                    status = "failed" if row["status"] in {"failed", "rejected"} else "waiting"
                elif row and row.get("system") == "5" and row["status"] == "failed":
                    status = "failed"
                else:
                    system = "5" if row and row.get("system") == "51" else "51"
                    state["requests"].append({
                        "year": int(year),
                        "request_id": "",
                        "system": system,
                        "status": "failed",
                        "target": combined_grib_path(year, folder).name,
                        "error": message,
                        "check": [],
                    })
                    status = "failed"
                log.warning("SEAS5 %s failed: %s", year, message)
            if status == "downloaded" and checker is not None:
                row = _latest_request(state, year)
                if row is not None and not row.get("checked"):
                    try:
                        row["check"] = list(checker(int(year)))
                    except Exception as exc:
                        row["check"] = [public_error(exc)]
                    row["checked"] = True
            save_request_state(path, state)
            if status == "submitted":
                submitted_now += 1
                busy = True
            if status == "downloaded":
                counts["downloaded"] += 1
            elif status in {"failed", "rejected"}:
                counts["failed"] += 1
            elif status == "submitted":
                counts["submitted"] += 1
                counts["waiting"] += 1
            elif status == "missing":
                counts["waiting"] += 1
            else:
                counts["waiting"] += 1
        counts["by_year"] = {str(year): status for year, status in tally(state, years).items()}
        log.info(
            "SEAS5 downloaded %s, waiting %s, failed %s",
            counts["downloaded"],
            counts["waiting"],
            counts["failed"],
        )
        if once or counts["waiting"] == 0:
            return counts
        time.sleep(pause)


def check_downloaded_year(year: int) -> list[str]:
    """Issue date, members, October–December days, and converted units for one saved file."""
    import xarray as xr

    path = combined_grib_path(year)
    problems = []
    try:
        ds = xr.open_dataset(
            path,
            engine="cfgrib",
            backend_kwargs={"indexpath": "", "filter_by_keys": {"shortName": "tp"}},
        )
    except Exception as exc:
        return [public_error(exc)]
    try:
        times = ds["time"].values if "time" in ds.coords or "time" in ds else []
        issue = issue_date_problem(times, year)
        if issue:
            problems.append(issue)
        try:
            member_name = _member_coord(ds)
        except RuntimeError as exc:
            problems.append(public_error(exc))
        else:
            count = int(np.size(np.asarray(ds[member_name].values)))
            if count < 25:
                problems.append(f"grib has {count} members, expected at least 25")
    finally:
        ds.close()
    try:
        daily = to_daily(year)
    except Exception as exc:
        problems.append(public_error(exc))
        return problems
    problems.extend(coverage_and_units(daily, year))
    return problems


def cds_client():
    """The datastores client. quiet=True so the key is not written to the log."""
    require_cds_key()
    import cdsapi

    legacy = cdsapi.Client(quiet=True, progress=False, wait_until_complete=False, debug=False)
    return legacy.client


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
        combined = combined_grib_path(year)
        path = combined if saved_grib(combined) else grib_path(year, short)
        backend = {"indexpath": ""}
        if path == combined:
            backend["filter_by_keys"] = {"shortName": short}
        ds = xr.open_dataset(path, engine="cfgrib", backend_kwargs=backend)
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
            if short == "tp":
                daily = np.vstack([metres_to_mm_per_day(row) for row in values])
            elif short == "ssrd":
                daily = np.vstack([joules_to_mj_per_day(row) for row in values])
            else:
                daily = kelvin_to_celsius(values)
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
    """Observed through 31 August, corrected member Sep–Dec (calendar year only)."""
    observed = real.loc[pd.Timestamp(year, 1, 1):pd.Timestamp(year, 8, 31), ["radn", "maxt", "mint", "rain"]]
    forecast = member.loc[pd.Timestamp(year, 9, 1):pd.Timestamp(year, 12, 31), ["radn", "maxt", "mint", "rain"]]
    combined = pd.concat([observed, forecast]).sort_index()
    expected = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    missing = expected.difference(combined.index)
    if len(missing):
        raise RuntimeError(f"Member weather for {year} is missing {len(missing)} days, first {list(missing[:5])}")
    return combined


def climatology_jan_mar(target_year: int) -> pd.DataFrame:
    """Mean daily weather for 1 Jan through 31 Mar of target_year+1 from season files on disk."""
    from agrisage_data.station import read_met

    exclude = {int(target_year), int(target_year) + 1}
    start = pd.Timestamp(target_year + 1, 1, 1)
    end = pd.Timestamp(target_year + 1, 3, 31)
    pieces = []
    folder = ROOT / "data" / "processed" / "met"
    for path in sorted(folder.glob("katumani_*.met")):
        sow = int(path.stem.rsplit("_", 1)[-1])
        if sow in exclude:
            continue
        frame = read_met(path)
        window = frame.loc[(frame.index.year == sow + 1) & (frame.index.month <= 3)]
        if window.empty:
            continue
        rows = []
        for d, row in window.iterrows():
            try:
                nd = pd.Timestamp(target_year + 1, d.month, d.day)
            except ValueError:
                continue
            rows.append((nd, row))
        if not rows:
            continue
        aligned = pd.DataFrame([r[1] for r in rows], index=pd.DatetimeIndex([r[0] for r in rows]))
        pieces.append(aligned)
    if not pieces:
        raise RuntimeError(f"No climatology sources for {target_year} Jan–Mar {target_year + 1}.")
    merged = pd.concat(pieces)
    return merged.groupby(merged.index).mean().sort_index().reindex(pd.date_range(start, end, freq="D"))


def stitch_member_season(
    real: pd.DataFrame,
    member: pd.DataFrame,
    year: int,
    climatology: pd.DataFrame,
) -> pd.DataFrame:
    """Jan–Aug observed, Sep–Dec member forecast, Jan–Mar next year climatology."""
    head = stitch_member(real, member, year)
    tail = climatology.loc[
        pd.Timestamp(year + 1, 1, 1):pd.Timestamp(year + 1, 3, 31),
        ["radn", "maxt", "mint", "rain"],
    ]
    combined = pd.concat([head, tail]).sort_index()
    expected = pd.date_range(f"{year}-01-01", f"{year + 1}-03-31", freq="D")
    missing = expected.difference(combined.index)
    if len(missing):
        raise RuntimeError(f"Season member weather for {year} missing {len(missing)} days.")
    return combined


def member_met_files(year: int, real: pd.DataFrame, corrected: pd.DataFrame, lat: float) -> list[Path]:
    corrected = corrected.copy()
    corrected["date"] = pd.to_datetime(corrected["date"])
    clim = climatology_jan_mar(year)
    folder = ROOT / "data" / "processed" / "met" / "seas5" / str(year)
    paths = []
    for member, frame in corrected.groupby("member"):
        frame = frame.set_index("date").sort_index()
        stitched = stitch_member_season(real, frame, year, clim)
        path = folder / f"member_{int(member):02d}.met"
        write_met(stitched, path, lat)
        paths.append(path)
    log.info("Wrote %d member weather files in %s", len(paths), folder)
    return paths


def season_observed(year: int) -> pd.DataFrame:
    from agrisage_data.weather import real_weather

    return real_weather(pd.Timestamp(year, 1, 1), pd.Timestamp(year, 12, 31), corrected=True)


def ensure_member_mets(year: int, daily_by_year: dict[int, pd.DataFrame], observed_by_year: dict[int, pd.DataFrame]) -> list[Path]:
    corrected, _, _ = monthly_correct_daily(year, daily_by_year[year], daily_by_year, observed_by_year)
    site = load_site()
    real = season_observed(year)
    return member_met_files(year, real, corrected, float(site["lat"]))


def system_for(year: int) -> str:
    path = system_table_path()
    if not path.exists():
        return ""
    table = pd.read_csv(path)
    used = sorted(set(table.loc[table["year"] == year, "system"].astype(str)))
    return ",".join(used)


BIAS_MONTHS = (9, 10, 11, 12)
RADN_CORRECTION_THRESHOLD = 1.0


def list_daily_years() -> list[int]:
    folder = ROOT / "data" / "processed" / "forecasts"
    years = []
    for path in folder.glob("seas5_*_daily.csv"):
        match = re.match(r"seas5_(\d{4})_daily", path.name)
        if match:
            years.append(int(match.group(1)))
    return sorted(years)


def observed_by_year(years: list[int]) -> dict[int, pd.DataFrame]:
    from agrisage_data.weather import real_weather

    observed = {}
    for year in years:
        start = pd.Timestamp(int(year), 1, 1)
        end = pd.Timestamp(int(year), 12, 31)
        try:
            observed[int(year)] = real_weather(start, end, corrected=True)
        except FileNotFoundError:
            log.warning("No observed weather for %s; skip in bias reference", year)
    return observed


def _monthly_forecast_mean(daily: pd.DataFrame, month: int) -> float:
    frame = daily.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    part = frame.loc[frame["date"].dt.month == month]
    if part.empty:
        return float("nan")
    return float(part.groupby("date")["rain"].mean().mean())


def _monthly_temp_mean(daily: pd.DataFrame, month: int, column: str) -> float:
    frame = daily.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    part = frame.loc[frame["date"].dt.month == month]
    if part.empty:
        return float("nan")
    return float(part.groupby("date")[column].mean().mean())


def monthly_leave_one_out_factors(
    target_year: int,
    daily_by_year: dict[int, pd.DataFrame],
    observed_by_year: dict[int, pd.DataFrame],
) -> tuple[dict[int, float], dict[str, dict[int, float]], list[int], bool]:
    """Rain multipliers and temperature offsets by month for one target year."""
    reference = sorted(y for y in daily_by_year if y != target_year and y in observed_by_year)
    rain_scale: dict[int, float] = {}
    offsets: dict[str, dict[int, float]] = {col: {} for col in ("maxt", "mint", "radn")}
    radn_vals = []
    for month in BIAS_MONTHS:
        obs_rain = [float(observed_by_year[y].loc[observed_by_year[y].index.month == month, "rain"].mean()) for y in reference]
        fc_rain = [_monthly_forecast_mean(daily_by_year[y], month) for y in reference]
        fc_mean = float(np.nanmean(fc_rain))
        rain_scale[month] = float(np.nanmean(obs_rain) / fc_mean) if fc_mean else 1.0
        for col in ("maxt", "mint", "radn"):
            obs_m = [
                float(observed_by_year[y].loc[observed_by_year[y].index.month == month, col].mean()) for y in reference
            ]
            fc_m = [_monthly_temp_mean(daily_by_year[y], month, col) for y in reference]
            offsets[col][month] = float(np.nanmean(obs_m) - np.nanmean(fc_m))
        radn_vals.append(abs(offsets["radn"][month]))
    radn_correct = bool(np.nanmean(radn_vals) > RADN_CORRECTION_THRESHOLD)
    return rain_scale, offsets, reference, radn_correct


def monthly_correct_daily(
    year: int,
    daily: pd.DataFrame,
    daily_by_year: dict[int, pd.DataFrame],
    observed_by_year: dict[int, pd.DataFrame],
) -> tuple[pd.DataFrame, list[int], bool]:
    rain_scale, offsets, years_used, radn_correct = monthly_leave_one_out_factors(year, daily_by_year, observed_by_year)
    out = daily.copy()
    out["date"] = pd.to_datetime(out["date"])
    for month in BIAS_MONTHS:
        mask = out["date"].dt.month == month
        out.loc[mask, "rain"] = (out.loc[mask, "rain"] * rain_scale[month]).clip(lower=0)
        out.loc[mask, "maxt"] = out.loc[mask, "maxt"] + offsets["maxt"][month]
        out.loc[mask, "mint"] = out.loc[mask, "mint"] + offsets["mint"][month]
        if radn_correct:
            out.loc[mask, "radn"] = out.loc[mask, "radn"] + offsets["radn"][month]
    return out, years_used, radn_correct


def onset_dates_by_member(daily: pd.DataFrame, year: int) -> list[pd.Timestamp]:
    frame = daily.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    onsets = []
    oct1 = pd.Timestamp(year, 10, 1)
    for member, part in frame.groupby("member"):
        series = part.set_index("date").sort_index().loc[oct1:, "rain"]
        rolling = series.rolling(3, min_periods=3).sum()
        hits = rolling[rolling >= 20]
        if hits.empty:
            continue
        onsets.append(hits.index[0] - pd.Timedelta(days=2))
    return onsets


def evaluation_summary_payload(
    year: int,
    corrected: pd.DataFrame,
    observed_by_year: dict[int, pd.DataFrame],
    years_used: list[int],
    radn_corrected: bool,
) -> dict:
    corrected = corrected.copy()
    corrected["date"] = pd.to_datetime(corrected["date"])
    ond = corrected.loc[corrected["date"].dt.month.isin([10, 11, 12])]
    totals = ond.groupby("member")["rain"].sum()
    real_ond = pd.Series(
        {
            y: float(observed_by_year[y].loc[pd.Timestamp(y, 10, 1):pd.Timestamp(y, 12, 31), "rain"].sum())
            for y in years_used
            if y in observed_by_year
        }
    )
    if year in real_ond.index and len(real_ond) >= 3:
        edges = tercile_edges(real_ond).loc[year]
    elif len(real_ond) >= 2:
        edges = {"low": float(real_ond.quantile(1 / 3)), "high": float(real_ond.quantile(2 / 3))}
    else:
        edges = {"low": float(real_ond.min()), "high": float(real_ond.max())}
    probs = chances(totals, edges["low"], edges["high"])
    onsets = onset_dates_by_member(corrected, year)
    onset_median = ""
    if onsets:
        onset_median = str(pd.Series(onsets).median().date())
    chance_dry = round(probs["chance_dry"], 4)
    chance_normal = round(probs["chance_normal"], 4)
    chance_wet = round(probs["chance_wet"], 4)
    gap = round(1 - (chance_dry + chance_normal + chance_wet), 4)
    chance_normal = round(chance_normal + gap, 4)
    forecast = {
        "year": int(year),
        "issued": f"{year}-09-01",
        "chance_dry": chance_dry,
        "chance_normal": chance_normal,
        "chance_wet": chance_wet,
        "median_rain_mm": round(float(totals.median()), 1),
        "members": int(totals.shape[0]),
        "source": "seas5",
        "member_ond_rain_mm": [round(float(v), 1) for v in totals.sort_index().tolist()],
        "ond_rain_p10": round(float(np.percentile(totals, 10)), 1),
        "ond_rain_p90": round(float(np.percentile(totals, 90)), 1),
        "mean_maxt": round(float(ond["maxt"].mean()), 2),
        "mean_mint": round(float(ond["mint"].mean()), 2),
        "onset_median": onset_median or None,
        "years_used": years_used,
        "radn_corrected": radn_corrected,
    }
    return {"forecast": forecast, "years_used": years_used}


def build_evaluation_summary(year: int, daily_by_year: dict[int, pd.DataFrame], observed_by_year: dict[int, pd.DataFrame]) -> dict:
    corrected, years_used, radn_corrected = monthly_correct_daily(year, daily_by_year[year], daily_by_year, observed_by_year)
    path = corrected_path(year)
    path.parent.mkdir(parents=True, exist_ok=True)
    corrected.to_csv(path, index=False)
    payload = evaluation_summary_payload(year, corrected, observed_by_year, years_used, radn_corrected)
    summary_path(year).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload
