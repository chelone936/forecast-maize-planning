"""Download CHIRPS daily rain and keep the grid cell nearest the site."""

import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import xarray as xr

from agrisage_data.site import ROOT, load_local, load_site

log = logging.getLogger(__name__)

# CHC moved these files in late 2026. The old folder products/CHIRPS-2.0
# now returns 404. The same files are served from products/CHIRPS/v2.0.
# The 1986 0.05-degree file is 1,048,703,228 bytes (about 1.0 GB).
BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_daily/netcdf"
P05_BYTES = 1_048_703_228


def year_url(year: int, res: str) -> str:
    return f"{BASE}/{res}/chirps-v2.0.{year}.days_{res}.nc"


def point_path(year: int, res: str) -> Path:
    return ROOT / "data" / "raw" / "chirps" / f"katumani_chirps_{year}_{res}.csv"


def netcdf_is_complete(path: Path, res: str) -> bool:
    """A short file is a partial download. p05 must reach the published 1986 size."""
    if not path.exists() or path.stat().st_size == 0:
        return False
    if res == "p05":
        return path.stat().st_size >= P05_BYTES
    return True


def _year_complete(path: Path, year: int) -> bool:
    if not path.exists() or path.stat().st_size == 0:
        return False
    df = pd.read_csv(path, parse_dates=["date"])
    start = pd.Timestamp(year, 1, 1)
    end = pd.Timestamp(year, 12, 31)
    expected = (end - start).days + 1
    return len(df) == expected and df["date"].min() == start and df["date"].max() == end and "rain" in df.columns


def _stream(url: str, dest: Path) -> None:
    """Download url to dest. A dropped connection resumes from the bytes already saved."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    last_error = None
    for attempt in range(1, 9):
        try:
            _stream_once(url, dest, part)
            return
        except (requests.exceptions.ChunkedEncodingError, requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            last_error = exc
            have = part.stat().st_size if part.exists() else 0
            log.warning("Download interrupted at %d bytes (%s). Attempt %d of 8.", have, exc.__class__.__name__, attempt)
            time.sleep(min(60, 5 * attempt))
    raise RuntimeError(f"Could not finish {url} after 8 attempts: {last_error}")


def _stream_once(url: str, dest: Path, part: Path) -> None:
    headers = {"User-Agent": "agrisage-data/0.1 (Katumani research)"}
    existing = part.stat().st_size if part.exists() else 0
    if existing:
        headers["Range"] = f"bytes={existing}-"
        log.info("Resuming %s at %d bytes", dest.name, existing)
    with requests.get(url, headers=headers, stream=True, timeout=(30, 300)) as response:
        if response.status_code == 404:
            raise FileNotFoundError(f"CHIRPS file not found: {url}\n{response.text[:300]}")
        if response.status_code == 416 and part.exists():
            part.replace(dest)
            return
        if response.status_code not in (200, 206):
            raise RuntimeError(f"CHIRPS HTTP {response.status_code} for {url}: {response.text[:300]}")
        mode = "ab" if response.status_code == 206 else "wb"
        if response.status_code == 200 and existing:
            log.info("Server ignored the resume request. Starting %s again.", dest.name)
        written = existing if mode == "ab" else 0
        with part.open(mode) as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if not chunk:
                    continue
                handle.write(chunk)
                written += len(chunk)
                if written // (100 * 1024 * 1024) != (written - len(chunk)) // (100 * 1024 * 1024):
                    log.info("%s downloaded %d MB", dest.name, written // (1024 * 1024))
    part.replace(dest)


def extract_point(path, lat: float, lon: float) -> pd.Series:
    """Rain at the grid cell nearest lat/lon. Does not load the whole grid."""
    ds = xr.open_dataset(path)
    try:
        names = list(ds.data_vars)
        if "precip" not in ds:
            raise RuntimeError(f"CHIRPS variable 'precip' not in {path}. Variables: {names}. Coords: {list(ds.coords)}")
        log.info("precip attrs=%s dims=%s", dict(ds["precip"].attrs), ds["precip"].dims)
        lat_name = "latitude" if "latitude" in ds.coords else "lat"
        lon_name = "longitude" if "longitude" in ds.coords else "lon"
        if lat_name not in ds.coords or lon_name not in ds.coords:
            raise RuntimeError(f"No lat/lon coords in {path}. Coords: {list(ds.coords)}")
        latitudes = ds[lat_name].values
        longitudes = ds[lon_name].values
        ilat = int(np.argmin(np.abs(latitudes - lat)))
        ilon = int(np.argmin(np.abs(longitudes - lon)))
        log.info(
            "CHIRPS nearest cell lat=%s lon=%s (asked %s, %s)",
            float(latitudes[ilat]),
            float(longitudes[ilon]),
            lat,
            lon,
        )
        point = ds["precip"].isel({lat_name: ilat, lon_name: ilon}).load()
        time_name = "time" if "time" in point.coords else point.dims[0]
        dates = pd.to_datetime(point[time_name].values)
        rain = pd.Series(np.asarray(point.values, dtype="float64"), index=dates, name="rain")
        rain.index.name = "date"
        # CHIRPS sometimes marks missing days as a large negative. Keep those
        # as missing and say so, rather than treating them as real rain.
        missing = rain < -100
        if missing.any():
            log.info("CHIRPS missing-looking values: %d days. First dates: %s", int(missing.sum()), list(rain.index[missing][:5]))
            rain = rain.mask(missing)
        return rain.sort_index()
    finally:
        ds.close()


def download_point_files(first: int, last: int, res: str = "p05", lat=None, lon=None) -> pd.DataFrame:
    site = load_site()
    lat = site["lat"] if lat is None else lat
    lon = site["lon"] if lon is None else lon
    if res not in {"p05", "p25"}:
        raise ValueError("res must be p05 or p25")
    n = last - first + 1
    each = "about 1 GB" if res == "p05" else "a few tens of MB"
    log.info("CHIRPS %s–%s at %s: %d file(s), %s each. The big file is deleted after the point is saved.", first, last, res, n, each)

    frames = []
    for year in range(int(first), int(last) + 1):
        csv_path = point_path(year, res)
        if _year_complete(csv_path, year):
            log.info("CHIRPS point already complete: %s", csv_path.name)
            frames.append(pd.read_csv(csv_path, parse_dates=["date"], index_col="date"))
            continue
        nc_path = ROOT / "data" / "raw" / "chirps" / f"chirps-v2.0.{year}.days_{res}.nc"
        if nc_path.exists() and not netcdf_is_complete(nc_path, res):
            log.warning(
                "CHIRPS %s is only %d bytes, so this year will be downloaded again.",
                nc_path.name,
                nc_path.stat().st_size,
            )
            nc_path.unlink()
        if not nc_path.exists():
            # A leftover .part file is resumed inside _stream. A finished year CSV was skipped above.
            _stream(year_url(year, res), nc_path)
        rain = extract_point(nc_path, lat, lon)
        out = rain.to_frame()
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(csv_path)
        nc_path.unlink(missing_ok=True)
        log.info("Saved %s and deleted the netCDF", csv_path.name)
        frames.append(out)

    combined = pd.concat(frames).sort_index()
    combined = combined[~combined.index.duplicated(keep="last")]
    all_path = ROOT / "data" / "raw" / "chirps" / f"katumani_chirps_{first}_{last}_{res}.csv"
    combined.to_csv(all_path)
    log.info("Wrote %s", all_path)
    return combined


# Catalog page UCSB-CHG/CHIRPS/DAILY, read 2026-11-25:
# band precipitation, units mm/d, pixel size 5566 m, one image per day.
# A summary sentence says 1981-01-01 to 2025-09-30. The availability line
# says 1981-01-01 to 2026-09-30. Both cover the study years. Public domain.
GEE_COLLECTION = "UCSB-CHG/CHIRPS/DAILY"
GEE_BAND = "precipitation"
GEE_SCALE = 5566

_AUTH_HELP = (
    "CHIRPS was not downloaded. Create config/local.yaml by copying config/local.example.yaml "
    "and set gee_project to a Google Cloud project registered for Earth Engine. "
    "Then run: earthengine authenticate"
)


def region_to_frame(rows) -> pd.DataFrame:
    """Turn an Earth Engine getRegion table into daily rain.

    The first row is the column names. time is milliseconds since 1970-01-01.
    """
    if not isinstance(rows, list) or len(rows) < 2 or not isinstance(rows[0], list):
        shown = repr(rows)
        raise RuntimeError(f"Earth Engine getRegion did not return a table. Got: {shown[:500]}")
    header = [str(name) for name in rows[0]]
    needed = ["time", "precipitation", "longitude", "latitude"]
    missing = [name for name in needed if name not in header]
    if missing:
        raise RuntimeError(f"Earth Engine columns are {header}, missing {missing}.")
    idx = {name: header.index(name) for name in needed}
    sample = rows[1][idx["time"]]
    if isinstance(sample, bool) or not isinstance(sample, (int, float)) or sample < 10**11:
        raise RuntimeError(f"Expected time in milliseconds since the epoch. First time value: {sample!r}")
    records = []
    for row in rows[1:]:
        when = row[idx["time"]]
        rain = row[idx["precipitation"]]
        if when is None or rain is None:
            continue
        records.append(
            {
                "date": pd.to_datetime(when, unit="ms").normalize(),
                "rain": float(rain),
                "longitude": float(row[idx["longitude"]]),
                "latitude": float(row[idx["latitude"]]),
            }
        )
    if not records:
        raise RuntimeError(f"Earth Engine returned no rain rows. Header: {header}")
    frame = pd.DataFrame.from_records(records).set_index("date").sort_index()
    return frame[~frame.index.duplicated(keep="last")]


def _gee_project() -> str:
    project = load_local().get("gee_project")
    if not project or str(project).strip() in {"", "your-earth-engine-project-id"}:
        raise RuntimeError(_AUTH_HELP)
    return str(project).strip()


def _init_ee():
    import ee

    project = _gee_project()
    try:
        ee.Initialize(project=project)
    except Exception as exc:
        raise RuntimeError(f"{_AUTH_HELP} Earth Engine said: {exc}") from exc
    return ee


def _auth_failure(exc: Exception) -> bool:
    text = str(exc).lower()
    return "authenticate" in text or "credentials" in text or "gee_project" in text


def _fetch_region(ee, year: int, point):
    collection = (
        ee.ImageCollection(GEE_COLLECTION)
        .filterDate(f"{year}-01-01", f"{year + 1}-01-01")
        .select(GEE_BAND)
    )
    last_error = None
    for attempt in range(1, 7):
        try:
            return collection.getRegion(point, GEE_SCALE).getInfo()
        except Exception as exc:
            if _auth_failure(exc):
                raise
            last_error = exc
            log.warning("Earth Engine request for %s failed (%s). Attempt %d of 6.", year, exc.__class__.__name__, attempt)
            time.sleep(min(60, 5 * attempt))
    raise RuntimeError(f"Earth Engine did not return {year} after 6 attempts: {last_error}")


def download_point_gee(first_year: int, last_year: int, lat=None, lon=None) -> pd.DataFrame:
    """Daily CHIRPS rain at one point, one Earth Engine request per year."""
    site = load_site()
    lat = float(site["lat"] if lat is None else lat)
    lon = float(site["lon"] if lon is None else lon)
    ee = _init_ee()
    point = ee.Geometry.Point([lon, lat])
    log.info(
        "CHIRPS via Earth Engine %s–%s at lon %s, lat %s. Collection %s, band %s, scale %s m.",
        first_year,
        last_year,
        lon,
        lat,
        GEE_COLLECTION,
        GEE_BAND,
        GEE_SCALE,
    )
    frames = []
    for year in range(int(first_year), int(last_year) + 1):
        csv_path = ROOT / "data" / "raw" / "chirps" / "gee" / f"chirps_{year}.csv"
        if _year_complete(csv_path, year):
            log.info("CHIRPS Earth Engine year already complete: %s", csv_path.name)
            frames.append(pd.read_csv(csv_path, parse_dates=["date"], index_col="date"))
            continue
        frame = region_to_frame(_fetch_region(ee, year, point))
        start = pd.Timestamp(year, 1, 1)
        end = pd.Timestamp(year, 12, 31)
        expected = (end - start).days + 1
        span = pd.date_range(frame.index.min(), frame.index.max(), freq="D") if len(frame) else pd.DatetimeIndex([])
        continuous = len(frame) > 0 and frame.index.equals(span) and bool(frame["rain"].notna().all())
        full_year = continuous and len(frame) == expected and frame.index.min() == start and frame.index.max() == end
        # A year still in progress has no 31 December image. Keep it when it starts on 1 January and reaches 31 March.
        partial_ok = (
            continuous
            and year >= pd.Timestamp.today().year
            and frame.index.min() == start
            and frame.index.max() >= pd.Timestamp(year, 3, 31)
        )
        if not full_year and not partial_ok:
            raise RuntimeError(
                f"Earth Engine {year} has {len(frame)} days, from {frame.index.min() if len(frame) else 'none'} to {frame.index.max() if len(frame) else 'none'}. Expected {expected} days."
            )
        if partial_ok and not full_year:
            log.info("CHIRPS %s is available through %s.", year, frame.index.max().date())
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(csv_path)
        log.info("Saved %s. Cell lat=%s lon=%s", csv_path.name, frame["latitude"].iloc[0], frame["longitude"].iloc[0])
        frames.append(frame)

    combined = pd.concat(frames).sort_index()
    combined = combined[~combined.index.duplicated(keep="last")]
    rain = combined[["rain"]]
    all_path = ROOT / "data" / "raw" / "chirps" / f"katumani_chirps_{int(first_year)}_{int(last_year)}.csv"
    rain.to_csv(all_path)
    log.info("Wrote %s", all_path)
    return rain


def download_point(first: int, last: int, res: str = "p05", lat=None, lon=None, method: str = "gee") -> pd.DataFrame:
    if method == "files":
        return download_point_files(first, last, res=res, lat=lat, lon=lon)
    if method == "gee":
        return download_point_gee(first, last, lat=lat, lon=lon)
    raise ValueError("method must be gee or files")
