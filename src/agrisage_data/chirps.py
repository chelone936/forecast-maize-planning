"""Download CHIRPS daily rain and keep the grid cell nearest the site."""

import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import xarray as xr

from agrisage_data.site import ROOT, load_site

log = logging.getLogger(__name__)

# CHC moved these files in late 2026. The old folder products/CHIRPS-2.0
# now returns 404. The same files are served from products/CHIRPS/v2.0.
# The 1986 0.05-degree file is 1,048,703,228 bytes (about 1.0 GB).
BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_daily/netcdf"


def year_url(year: int, res: str) -> str:
    return f"{BASE}/{res}/chirps-v2.0.{year}.days_{res}.nc"


def point_path(year: int, res: str) -> Path:
    return ROOT / "data" / "raw" / "chirps" / f"katumani_chirps_{year}_{res}.csv"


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


def download_point(first: int, last: int, res: str = "p05", lat=None, lon=None) -> pd.DataFrame:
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
        if not nc_path.exists():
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
