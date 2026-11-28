"""Sentinel-1 and Sentinel-2 at Katumani, via Google Earth Engine.

Leakage rule: a satellite observation dated on or after 1 September of the
target year must never be given to the planning agents for that year.
`available_to_agents` enforces the cut. Later images are for scoring only,
after the season.
"""

import logging

import pandas as pd

from agrisage_data.site import ROOT, load_local, load_site

log = logging.getLogger(__name__)

S2_COLLECTION = "COPERNICUS/S2_SR_HARMONIZED"
S1_COLLECTION = "COPERNICUS/S1_GRD"
# SCL: 4 vegetation, 5 not vegetated (bare soil), 6 water. Clouds and shadow are dropped.
S2_KEEP_SCL = (4, 5, 6)
DEFAULT_START = "2017-01-01"
DEFAULT_END = "2024-12-31"

AUTH_HELP = (
    "Earth Engine is not ready, so Sentinel was not downloaded.\n"
    "1. Sign up for Earth Engine for non-commercial/research use.\n"
    "2. Create or choose a Google Cloud project registered for Earth Engine.\n"
    "3. Run: earthengine authenticate\n"
    "4. Copy config/local.example.yaml to config/local.yaml and set gee_project to that project id.\n"
    "Do not commit config/local.yaml."
)


def issue_date(year: int) -> pd.Timestamp:
    site = load_site()
    month = int(site.get("forecast_issue_month", 9))
    return pd.Timestamp(int(year), month, 1)


def available_to_agents(df: pd.DataFrame, year: int) -> pd.DataFrame:
    """Rows strictly before the forecast issue date. Later rows stay out of the agents."""
    if "date" not in df.columns:
        raise ValueError("Sentinel table needs a date column.")
    cutoff = issue_date(year)
    dates = pd.to_datetime(df["date"])
    kept = df.loc[dates < cutoff].copy()
    log.info("Sentinel for %s: kept %d of %d rows dated before %s", year, len(kept), len(df), cutoff.date())
    return kept


def _ee():
    try:
        import ee
    except ImportError as exc:
        raise RuntimeError(AUTH_HELP) from exc
    project = str(load_local().get("gee_project") or "").strip()
    if project in {"", "your-earth-engine-project-id"}:
        raise RuntimeError(AUTH_HELP)
    try:
        ee.Initialize(project=project)
    except Exception as exc:
        raise RuntimeError(f"{AUTH_HELP}\nEarth Engine said: {exc}") from exc
    return ee


def _region(ee, buffer_m: float):
    site = load_site()
    point = ee.Geometry.Point([float(site["lon"]), float(site["lat"])])
    return point.buffer(float(buffer_m))


def _years(start: str, end: str) -> list[int]:
    return list(range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1))


def _year_bounds(year: int, start: str, end: str) -> tuple[str, str]:
    first = max(pd.Timestamp(start), pd.Timestamp(year, 1, 1))
    last = min(pd.Timestamp(end), pd.Timestamp(year, 12, 31))
    # filterDate end is exclusive
    return first.strftime("%Y-%m-%d"), (last + pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def _cached(path, year: int, start: str, end: str) -> pd.DataFrame | None:
    if not path.exists() or path.stat().st_size == 0:
        return None
    frame = pd.read_csv(path, parse_dates=["date"])
    if frame.empty:
        return None
    first, last_exclusive = _year_bounds(year, start, end)
    last = pd.Timestamp(last_exclusive) - pd.Timedelta(days=1)
    inside = frame[(frame["date"] >= first) & (frame["date"] <= last)]
    if inside.empty:
        return None
    log.info("Using cached %s", path.name)
    return inside


def _properties(collection, fields: list[str]) -> pd.DataFrame:
    rows = {name: collection.aggregate_array(name).getInfo() for name in fields}
    return pd.DataFrame(rows)


def sentinel2_ndvi(start: str = DEFAULT_START, end: str = DEFAULT_END, buffer_m: float = 2000) -> pd.DataFrame:
    """Mean NDVI inside the site buffer, one row per Sentinel-2 date."""
    ee = _ee()
    region = _region(ee, buffer_m)
    folder = ROOT / "data" / "raw" / "sentinel"
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    for year in _years(start, end):
        path = folder / f"s2_ndvi_{year}.csv"
        cached = _cached(path, year, start, end)
        if cached is not None:
            frames.append(cached)
            continue
        y0, y1 = _year_bounds(year, start, end)
        collection = (
            ee.ImageCollection(S2_COLLECTION)
            .filterBounds(region)
            .filterDate(y0, y1)
            .map(_s2_image(ee, region))
        )
        frame = _properties(collection, ["date", "ndvi", "cloud_free_fraction"])
        frame.to_csv(path, index=False)
        log.info("Saved %s (%d images)", path.name, len(frame))
        frames.append(frame)
    combined = _combine(frames)
    out = folder / f"s2_ndvi_{pd.Timestamp(start):%Y%m%d}_{pd.Timestamp(end):%Y%m%d}.csv"
    combined.to_csv(out, index=False)
    return combined


def _s2_image(ee, region):
    def attach(img):
        scl = img.select("SCL")
        mask = scl.eq(S2_KEEP_SCL[0])
        for value in S2_KEEP_SCL[1:]:
            mask = mask.Or(scl.eq(value))
        ndvi = img.normalizedDifference(["B8", "B4"]).rename("ndvi").updateMask(mask)
        stats = ndvi.addBands(mask.rename("clear")).reduceRegion(
            reducer=ee.Reducer.mean(), geometry=region, scale=10, maxPixels=1_000_000_000
        )
        return img.set({
            "date": img.date().format("YYYY-MM-dd"),
            "ndvi": stats.get("ndvi"),
            "cloud_free_fraction": stats.get("clear"),
        })

    return attach


def sentinel1_backscatter(start: str = DEFAULT_START, end: str = DEFAULT_END, buffer_m: float = 2000) -> pd.DataFrame:
    """Mean VV and VH backscatter in dB. Radar sees soil moisture and crop structure through clouds."""
    ee = _ee()
    region = _region(ee, buffer_m)
    folder = ROOT / "data" / "raw" / "sentinel"
    folder.mkdir(parents=True, exist_ok=True)
    orbit = _choose_orbit(ee, region, start, end)
    frames = []
    for year in _years(start, end):
        path = folder / f"s1_{orbit.lower()}_{year}.csv"
        cached = _cached(path, year, start, end)
        if cached is not None:
            frames.append(cached)
            continue
        y0, y1 = _year_bounds(year, start, end)
        collection = _s1_collection(ee, region, y0, y1, orbit).map(_s1_image(ee, region))
        frame = _properties(collection, ["date", "vv_db", "vh_db"])
        frame["orbit"] = orbit
        frame.to_csv(path, index=False)
        log.info("Saved %s (%d images)", path.name, len(frame))
        frames.append(frame)
    combined = _combine(frames)
    out = folder / f"s1_{orbit.lower()}_{pd.Timestamp(start):%Y%m%d}_{pd.Timestamp(end):%Y%m%d}.csv"
    combined.to_csv(out, index=False)
    return combined


def _s1_collection(ee, region, start: str, end: str, orbit: str):
    return (
        ee.ImageCollection(S1_COLLECTION)
        .filterBounds(region)
        .filterDate(start, end)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.eq("orbitProperties_pass", orbit))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
    )


def _choose_orbit(ee, region, start: str, end: str) -> str:
    note = ROOT / "data" / "raw" / "sentinel" / "s1_orbit.txt"
    if note.exists() and note.stat().st_size:
        chosen = note.read_text(encoding="utf-8").strip()
        log.info("Sentinel-1 orbit already chosen: %s", chosen)
        return chosen
    counts = {}
    for direction in ("ASCENDING", "DESCENDING"):
        counts[direction] = int(_s1_collection(ee, region, start, end, direction).size().getInfo())
    chosen = max(counts, key=counts.get)
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(chosen, encoding="utf-8")
    log.info("Sentinel-1 image counts %s. Using %s (the direction with more images).", counts, chosen)
    return chosen


def _s1_image(ee, region):
    def attach(img):
        stats = img.select(["VV", "VH"]).reduceRegion(
            reducer=ee.Reducer.mean(), geometry=region, scale=10, maxPixels=1_000_000_000
        )
        return img.set({
            "date": img.date().format("YYYY-MM-dd"),
            "vv_db": stats.get("VV"),
            "vh_db": stats.get("VH"),
        })

    return attach


def _combine(frames: list[pd.DataFrame]) -> pd.DataFrame:
    if not frames:
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    if "date" in combined.columns:
        combined["date"] = pd.to_datetime(combined["date"])
        combined = combined.sort_values("date")
    return combined

