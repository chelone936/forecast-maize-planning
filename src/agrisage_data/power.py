"""Download NASA POWER daily weather for one point."""

import logging
from pathlib import Path

import pandas as pd
import requests

from agrisage_data.site import ROOT, load_site

log = logging.getLogger(__name__)

API = "https://power.larc.nasa.gov/api/temporal/daily/point"
RENAME = {
    "ALLSKY_SFC_SW_DWN": "radn",
    "T2M_MAX": "maxt",
    "T2M_MIN": "mint",
    "PRECTOTCORR": "rain_power",
}


def _ymd(value) -> str:
    text = str(value).replace("-", "")
    if len(text) == 4:
        raise ValueError(f"Expected a date, got a bare year: {value}")
    return text


def output_path(start, end) -> Path:
    return ROOT / "data" / "raw" / "power" / f"katumani_power_{_ymd(start)}_{_ymd(end)}.csv"


def _complete(path: Path, start: str, end: str) -> bool:
    if not path.exists() or path.stat().st_size == 0:
        return False
    df = pd.read_csv(path, parse_dates=["date"])
    expected = (pd.Timestamp(end) - pd.Timestamp(start)).days + 1
    cols = {"radn", "maxt", "mint", "rain_power"}
    return len(df) == expected and cols.issubset(df.columns) and df["date"].min() == pd.Timestamp(start) and df["date"].max() == pd.Timestamp(end)


def _fetch(start: str, end: str, lat: float, lon: float) -> pd.DataFrame:
    params = {
        "parameters": ",".join(RENAME),
        "community": "AG",
        "latitude": lat,
        "longitude": lon,
        "start": start,
        "end": end,
        "format": "JSON",
    }
    response = requests.get(API, params=params, timeout=180)
    if response.status_code != 200:
        raise RuntimeError(f"NASA POWER HTTP {response.status_code}: {response.text[:500]}")
    payload = response.json()
    header = payload.get("header") or {}
    fill = header.get("fill_value", -999)
    log.info("POWER fill_value=%s header_keys=%s", fill, list(header))
    geometry = payload.get("geometry") or {}
    coords = geometry.get("coordinates")
    elevation = None
    if isinstance(coords, list) and len(coords) >= 3:
        elevation = coords[2]
        log.info("POWER cell lon=%s lat=%s elevation_m=%s", coords[0], coords[1], coords[2])
    else:
        log.info("POWER geometry has no cell elevation. geometry=%s", geometry)

    parameter = (payload.get("properties") or {}).get("parameter")
    if not isinstance(parameter, dict):
        raise RuntimeError(f"Unexpected POWER payload keys: {list(payload)}")
    missing = [name for name in RENAME if name not in parameter]
    if missing:
        raise RuntimeError(f"POWER parameters missing: {missing}. Got {list(parameter)}")

    frames = []
    for name, column in RENAME.items():
        values = parameter[name]
        if not isinstance(values, dict):
            raise RuntimeError(f"POWER {name} is {type(values).__name__}, expected a date map")
        series = pd.Series(
            {pd.Timestamp(day): value for day, value in values.items() if str(day).isdigit()},
            name=column,
            dtype="float64",
        )
        frames.append(series)
    df = pd.concat(frames, axis=1).sort_index()
    df.index.name = "date"
    df = df.replace(fill, pd.NA)
    # The documented missing marker, if the header names a different one.
    df = df.replace(-999, pd.NA)
    df.attrs["elevation_m"] = elevation
    return df


def download(start, end, lat=None, lon=None) -> pd.DataFrame:
    """Save one CSV for the whole requested span. Skip it if that file is complete."""
    site = load_site()
    lat = site["lat"] if lat is None else lat
    lon = site["lon"] if lon is None else lon
    start_s, end_s = _ymd(start), _ymd(end)
    path = output_path(start_s, end_s)
    if _complete(path, start_s, end_s):
        log.info("POWER already complete: %s", path)
        df = pd.read_csv(path, parse_dates=["date"], index_col="date")
        return df

    log.info("Downloading POWER %s to %s", start_s, end_s)
    try:
        df = _fetch(start_s, end_s, lat, lon)
        elevation = df.attrs.get("elevation_m")
    except RuntimeError as exc:
        text = str(exc)
        if not any(token in text for token in ("HTTP 400", "HTTP 422", "HTTP 413")):
            raise
        log.warning("POWER rejected the full span (%s). Trying one year at a time.", exc)
        years = range(int(start_s[:4]), int(end_s[:4]) + 1)
        pieces = []
        for year in years:
            y0 = f"{year}0101" if year != int(start_s[:4]) else start_s
            y1 = f"{year}1231" if year != int(end_s[:4]) else end_s
            pieces.append(_fetch(y0, y1, lat, lon))
        df = pd.concat(pieces).sort_index()
        df = df[~df.index.duplicated(keep="last")]
        elevation = pieces[-1].attrs.get("elevation_m")

    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    if elevation is not None:
        path.with_suffix(".elevation.txt").write_text(str(elevation), encoding="utf-8")
    log.info("Wrote %s (%d days)", path, len(df))
    return df
