"""Sentinel-1 and Sentinel-2 at Katumani, via Google Earth Engine.

Leakage rule: a satellite observation dated on or after 1 September of the
target year must never be given to the planning agents for that year.
`available_to_agents` enforces the cut. Later images are for scoring only,
after the season.
"""

import json
import logging
from pathlib import Path

import pandas as pd

from agrisage_data.site import ROOT, load_local, load_site

log = logging.getLogger(__name__)

S2_COLLECTION = "COPERNICUS/S2_SR_HARMONIZED"
S1_COLLECTION = "COPERNICUS/S1_GRD"
# SCL: 4 vegetation, 5 not vegetated (bare soil), 6 water. Clouds and shadow are dropped.
S2_KEEP_SCL = (4, 5, 6)
# Scene cloud cover. An image at or above this, or with no percentage, is dropped.
CLOUD_LIMIT = 80.0
S2_COLUMNS = ["date", "ndvi", "cloud_free_fraction"]
S1_COLUMNS = ["date", "vv_db", "vh_db", "orbit"]
DEFAULT_START = "2017-01-01"
DEFAULT_END = "2024-12-31"

AUTH_HELP = (
    "Sentinel was not downloaded. Create config/local.yaml by copying config/local.example.yaml "
    "and set gee_project to a Google Cloud project registered for Earth Engine. "
    "Then run: earthengine authenticate"
)


def pixel_is_clear(scl: int) -> bool:
    """True for the scene classes kept in the NDVI mask."""
    return int(scl) in S2_KEEP_SCL


def cloud_image_counts(percentages, limit: float = CLOUD_LIMIT) -> dict:
    """Images kept versus dropped. A missing cloud percentage is dropped."""
    values = list(percentages)
    kept = 0
    for value in values:
        if value is None or pd.isna(value):
            continue
        if float(value) <= limit:
            kept += 1
    seen = len(values)
    return {"images_seen": seen, "images_kept": kept, "images_dropped": seen - kept}


def as_sentinel_table(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    missing = [name for name in columns if name not in frame.columns]
    if missing:
        raise ValueError(f"Sentinel table is missing {missing}. Columns: {list(frame.columns)}")
    out = frame.loc[:, columns].copy()
    out["date"] = pd.to_datetime(out["date"])
    return out.sort_values("date")


def readme_text(start: str, end: str, buffer_m: float, s2_counts: dict | None, s1_rows: int | None, orbit: str | None) -> str:
    lines = [
        "# Sentinel at Katumani",
        "",
        "Source: Google Earth Engine.",
        f"Sentinel-2 collection: {S2_COLLECTION} (surface reflectance).",
        f"Sentinel-1 collection: {S1_COLLECTION} (GRD).",
        f"Area: a {buffer_m:.0f} m buffer around the site in config/site.yaml.",
        f"Dates requested: {start} to {end}.",
        "Earth Engine filterDate treats the end day as exclusive, so the request runs through the day after that date.",
        "",
        "Sentinel-2: an image is dropped when CLOUDY_PIXEL_PERCENTAGE is missing or above "
        f"{CLOUD_LIMIT:.0f}. On a kept image, NDVI uses pixels with scene class 4 (vegetation), "
        "5 (bare soil), or 6 (water). NDVI = (B8 - B4) / (B8 + B4), then the mean inside the buffer. "
        "cloud_free_fraction is the share of those clear pixels.",
        "",
    ]
    if s2_counts is None:
        lines.append("Sentinel-2 image counts are not stated: a cached year did not store how many images were dropped.")
    else:
        lines.append(
            f"Sentinel-2 images seen: {s2_counts['images_seen']}. "
            f"Kept: {s2_counts['images_kept']}. "
            f"Dropped for cloud: {s2_counts['images_dropped']}."
        )
    lines.extend([
        "",
        "Sentinel-1: IW mode, polarisations VV and VH. The value is the mean backscatter in dB inside the same buffer. "
        "The orbit pass with more images (ascending or descending) is the one that is saved.",
        "",
    ])
    if s1_rows is None:
        lines.append("Sentinel-1 was not part of this run.")
    else:
        lines.append(f"Sentinel-1 dates saved: {s1_rows}. Orbit: {orbit}.")
    lines.append("")
    return "\n".join(lines)


def write_processed(filename: str, frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    folder = ROOT / "data" / "processed" / "sentinel"
    folder.mkdir(parents=True, exist_ok=True)
    if frame.empty:
        frame = pd.DataFrame(columns=columns)
    table = as_sentinel_table(frame, columns)
    out = table.copy()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    path = folder / filename
    out.to_csv(path, index=False)
    log.info("Saved %s", path)
    return table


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


def table_from_properties(rows: list[dict], fields: list[str]) -> pd.DataFrame:
    """One row per image. A missing value stays on its own date."""
    return pd.DataFrame([{name: row.get(name) for name in fields} for row in rows], columns=fields)


def _properties(collection, fields: list[str]) -> pd.DataFrame:
    import ee

    # aggregate_array drops nulls, so a missing NDVI used to shift the dates.
    payload = collection.toList(10000).map(lambda img: ee.Image(img).toDictionary(fields)).getInfo()
    return table_from_properties(payload, fields)


def _add_counts(total: dict, piece: dict) -> None:
    for key in total:
        total[key] += int(piece[key])


def _read_counts(path) -> dict | None:
    note = path.with_suffix(".json")
    if not note.exists():
        return None
    data = json.loads(note.read_text(encoding="utf-8"))
    needed = {"images_seen", "images_kept", "images_dropped"}
    if not needed.issubset(data):
        return None
    return {key: int(data[key]) for key in needed}


def sentinel2_ndvi(start: str = DEFAULT_START, end: str = DEFAULT_END, buffer_m: float = 2000):
    """Mean NDVI inside the site buffer, one row per kept Sentinel-2 date.

    Returns the table and the image counts. Counts are None when a cached year
    did not record how many images were dropped, so those numbers are not invented.
    """
    ee = _ee()
    region = _region(ee, buffer_m)
    folder = ROOT / "data" / "raw" / "sentinel"
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    total = {"images_seen": 0, "images_kept": 0, "images_dropped": 0}
    counts_known = True
    for year in _years(start, end):
        path = folder / f"s2_ndvi_{year}.csv"
        cached = _cached(path, year, start, end)
        if cached is not None:
            frames.append(cached)
            saved = _read_counts(path)
            if saved is None:
                counts_known = False
            else:
                _add_counts(total, saved)
            continue
        y0, y1 = _year_bounds(year, start, end)
        raw = ee.ImageCollection(S2_COLLECTION).filterBounds(region).filterDate(y0, y1)
        seen = int(raw.size().getInfo())
        kept_images = raw.filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", CLOUD_LIMIT))
        kept_n = int(kept_images.size().getInfo())
        piece = {"images_seen": seen, "images_kept": kept_n, "images_dropped": seen - kept_n}
        collection = kept_images.map(_s2_image(ee, region))
        frame = _properties(collection, ["date", "ndvi", "cloud_free_fraction"])
        frame.to_csv(path, index=False)
        path.with_suffix(".json").write_text(json.dumps(piece) + "\n", encoding="utf-8")
        log.info("Saved %s (%d images kept, %d dropped)", path.name, piece["images_kept"], piece["images_dropped"])
        _add_counts(total, piece)
        frames.append(frame)
    combined = _combine(frames)
    out = folder / f"s2_ndvi_{pd.Timestamp(start):%Y%m%d}_{pd.Timestamp(end):%Y%m%d}.csv"
    combined.to_csv(out, index=False)
    return combined, (total if counts_known else None)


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


def sentinel1_backscatter(start: str = DEFAULT_START, end: str = DEFAULT_END, buffer_m: float = 2000):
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
    return combined, orbit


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


def _date_strings(values) -> pd.Series:
    return pd.to_datetime(values).dt.strftime("%Y-%m-%d")


def _october_february_overlap(start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    """The part of a gap that falls in 1 October through the end of February.

    A long dry-season gap is listed only for the days that sit inside that window,
    and only when those days themselves exceed the limit.
    """
    overlaps = []
    for year in range(int(start.year) - 1, int(end.year) + 1):
        window_start = pd.Timestamp(year, 10, 1)
        window_end = pd.Timestamp(year + 1, 3, 1) - pd.Timedelta(days=1)
        left = max(start, window_start)
        right = min(end, window_end)
        days = int((right - left).days)
        if days > 0:
            overlaps.append({"start": left.strftime("%Y-%m-%d"), "end": right.strftime("%Y-%m-%d"), "days": days})
    return overlaps


def measurement_problems(
    frame: pd.DataFrame,
    nan_columns: list[str],
    range_columns: list[str] | None = None,
    low: float = -1.0,
    high: float = 1.0,
    gap_days: int = 30,
) -> dict:
    """NDVI range, missing values, repeated dates, and long October–February gaps.

    The table is not changed. NaN is reported on its own, not as a value outside the range.
    """
    if "date" not in frame.columns:
        raise ValueError("Sentinel table needs a date column.")
    dates = pd.to_datetime(frame["date"])
    text = _date_strings(dates)
    outside = []
    for column in range_columns or []:
        values = pd.to_numeric(frame[column], errors="coerce")
        bad = values.notna() & ((values < low) | (values > high))
        for date, value in zip(text[bad], values[bad]):
            outside.append({"date": date, "column": column, "value": float(value)})
    missing = []
    for column in nan_columns:
        values = pd.to_numeric(frame[column], errors="coerce")
        for date in text[values.isna()]:
            missing.append({"date": date, "column": column})
    duplicated = sorted(set(text[text.duplicated(keep=False)]))
    gaps = []
    ordered = pd.Series(pd.to_datetime(text.dropna().unique())).sort_values()
    for earlier, later in zip(ordered, ordered.iloc[1:]):
        for overlap in _october_february_overlap(earlier, later):
            if overlap["days"] > gap_days:
                gaps.append(overlap)
    present = text.dropna()
    return {
        "rows": int(len(frame)),
        "first": None if present.empty else str(present.min()),
        "last": None if present.empty else str(present.max()),
        "outside_range": outside,
        "nan_dates": missing,
        "duplicate_dates": duplicated,
        "long_gaps": gaps,
    }


def cloud_counts_by_year(folder) -> list[dict]:
    """Kept and dropped Sentinel-2 images, one row per year sidecar."""
    folder = ROOT / "data" / "raw" / "sentinel" if folder is None else folder
    rows = []
    for path in sorted(Path(folder).glob("s2_ndvi_*.json")):
        year_text = path.stem.rsplit("_", 1)[-1]
        if not year_text.isdigit():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append({
            "year": int(year_text),
            "images_seen": int(data["images_seen"]),
            "images_kept": int(data["images_kept"]),
            "images_dropped": int(data["images_dropped"]),
        })
    return rows

