"""Katumani soil profile from the APSIM file, plus one SoilGrids query."""

import json
import logging
from pathlib import Path

import pandas as pd
import requests

from agrisage_data.site import ROOT, load_site

log = logging.getLogger(__name__)

TARGET = ["Simulations", "Validation", "Africa", "JMW2Katumani", "JMW2Katumani", "Field", "soil"]
SOILGRIDS = "https://rest.isric.org/soilgrids/v2.0/properties/query"
DEPTHS = ["0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm"]
PROPERTIES = ["clay", "sand", "soc", "bdod"]


def _find_soil(node, path):
    if not isinstance(node, dict):
        return None
    name = node.get("Name")
    here = path + ([name] if isinstance(name, str) else [])
    if here[-len(TARGET):] == TARGET and "Soil" in str(node.get("$type", "")):
        return node
    for child in node.get("Children") or []:
        found = _find_soil(child, here)
        if found is not None:
            return found
    return None


def read_katumani_profile(path=None) -> pd.DataFrame:
    path = Path(path) if path else ROOT / "data" / "raw" / "apsim" / "Maize.apsimx"
    data = json.loads(path.read_text(encoding="utf-8"))
    soil = _find_soil(data, [])
    if soil is None:
        raise ValueError(f"Katumani soil not found in {path}")
    physical = next(c for c in soil["Children"] if "Physical" in str(c.get("$type", "")))
    thickness = physical["Thickness"]
    top = 0.0
    rows = []
    for i, thick in enumerate(thickness):
        dul = physical["DUL"][i]
        ll15 = physical["LL15"][i]
        rows.append(
            {
                "layer": i + 1,
                "depth_top_mm": top,
                "depth_bottom_mm": top + thick,
                "thickness_mm": thick,
                "bd": physical["BD"][i],
                "ll15": ll15,
                "dul": dul,
                "sat": physical["SAT"][i],
                # mm of water the crop can use: fraction full minus fraction dry, times depth.
                "usable_water_mm": (dul - ll15) * thick,
            }
        )
        top += thick
    return pd.DataFrame(rows)


def _parse_soilgrids(payload: dict) -> pd.DataFrame:
    layers = (payload.get("properties") or {}).get("layers")
    if not isinstance(layers, list):
        raise RuntimeError(f"Unexpected SoilGrids keys: {list(payload)}")
    rows = []
    for layer in layers:
        factor = layer["unit_measure"]["d_factor"]
        unit = layer["unit_measure"].get("target_units") or layer["unit_measure"].get("mapped_units")
        for depth in layer["depths"]:
            raw = depth["values"]["mean"]
            rows.append(
                {
                    "property": layer["name"],
                    "depth": depth["label"],
                    "raw_mean": raw,
                    "value": None if raw is None else raw / factor,
                    "unit": unit,
                }
            )
    return pd.DataFrame(rows)


def query_soilgrids(lat=None, lon=None) -> pd.DataFrame | None:
    """One SoilGrids request. A later call reads the saved JSON."""
    site = load_site()
    lat = site["lat"] if lat is None else lat
    lon = site["lon"] if lon is None else lon
    cache = ROOT / "data" / "raw" / "soil" / "soilgrids_katumani.json"
    if cache.exists() and cache.stat().st_size > 100:
        log.info("Using cached SoilGrids response %s", cache)
        return _parse_soilgrids(json.loads(cache.read_text(encoding="utf-8")))

    params = [("lat", lat), ("lon", lon), ("value", "mean")]
    params += [("property", name) for name in PROPERTIES]
    params += [("depth", depth) for depth in DEPTHS]
    try:
        response = requests.get(SOILGRIDS, params=params, timeout=180)
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        log.error("SoilGrids request failed: %s", exc)
        return None
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(payload), encoding="utf-8")
    log.info("Cached SoilGrids response at %s", cache)
    return _parse_soilgrids(payload)
