"""Compact pre-season Sentinel context for the climate agent."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from agrisage_data.sentinel import available_to_agents
from agrisage_data.site import ROOT


def _latest_ndvi_summary(frame: pd.DataFrame, year: int) -> dict | None:
    kept = available_to_agents(frame, year)
    if kept.empty or "ndvi" not in kept.columns:
        return None
    kept = kept.copy()
    kept["date"] = pd.to_datetime(kept["date"])
    latest = kept.sort_values("date").iloc[-1]
    doy = int(latest["date"].day_of_year)
    peers = []
    for y in kept["date"].dt.year.unique():
        if int(y) == year:
            continue
        same = kept.loc[kept["date"].dt.year == y]
        near = same.iloc[(same["date"].dt.day_of_year - doy).abs().argsort()[:1]]
        if not near.empty:
            peers.append(float(near["ndvi"].iloc[0]))
    latest_ndvi = float(latest["ndvi"])
    note = f"Latest NDVI before 1 September: {latest_ndvi:.3f} on {latest['date'].date()}."
    if peers:
        med = float(pd.Series(peers).median())
        note += f" Versus median {med:.3f} on the same time of year in other seasons on file."
    return {"latest_date": str(latest["date"].date()), "latest_ndvi": latest_ndvi, "note": note}


def _jja_s1_summary(frame: pd.DataFrame, year: int) -> dict | None:
    kept = available_to_agents(frame, year)
    if kept.empty:
        return None
    kept = kept.copy()
    kept["date"] = pd.to_datetime(kept["date"])
    jja = kept.loc[(kept["date"].dt.month >= 6) & (kept["date"].dt.month <= 8) & (kept["date"].dt.year == year)]
    if jja.empty:
        return None
    cols = [c for c in ("vv", "vh") if c in jja.columns]
    if not cols:
        return None
    means = {c: float(jja[c].mean()) for c in cols}
    peers = []
    for y in range(int(kept["date"].dt.year.min()), int(kept["date"].dt.year.max()) + 1):
        if y == year:
            continue
        block = kept.loc[(kept["date"].dt.year == y) & (kept["date"].dt.month >= 6) & (kept["date"].dt.month <= 8)]
        if not block.empty and cols:
            peers.append(float(block[cols[0]].mean()))
    note = "June–August Sentinel-1 means (dB): " + ", ".join(f"{k} {v:.2f}" for k, v in means.items()) + "."
    if peers:
        note += f" Versus median {cols[0]} {float(pd.Series(peers).median()):.2f} in other years."
    return {"jja_means_db": means, "note": note}


def build_pre_season_summary(year: int) -> dict | None:
    folder = ROOT / "data" / "processed" / "sentinel"
    if not folder.is_dir():
        return None
    out: dict = {}
    for path in sorted(folder.glob("s2_ndvi_*.csv")):
        out["ndvi"] = _latest_ndvi_summary(pd.read_csv(path), year)
    for path in sorted(folder.glob("s1_backscatter_*.csv")):
        out["s1"] = _jja_s1_summary(pd.read_csv(path), year)
    return out or None