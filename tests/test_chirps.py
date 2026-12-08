"""Point extraction from a tiny CHIRPS-like file, so the big download is not required."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from agrisage_data.chirps import _gee_project, _year_complete, extract_point, netcdf_is_complete, region_to_frame


def test_extract_nearest_cell(tmp_path):
    time = pd.date_range("1986-01-01", periods=2, freq="D")
    lat = [-3.0, -1.5, 0.0]
    lon = [36.0, 37.25, 39.0]
    # Value at lat -1.5, lon 37.25 is 5 on day 1 and 8 on day 2.
    precip = np.zeros((2, 3, 3))
    precip[:, 1, 1] = [5.0, 8.0]
    ds = xr.Dataset(
        {"precip": (("time", "latitude", "longitude"), precip)},
        coords={"time": time, "latitude": lat, "longitude": lon},
    )
    path = tmp_path / "tiny.nc"
    ds.to_netcdf(path)
    rain = extract_point(path, lat=-1.58, lon=37.24)
    assert list(rain.round(3)) == [5.0, 8.0]


def test_chirps_2026_has_every_day_through_march():
    path = Path(__file__).resolve().parents[1] / "data" / "raw" / "chirps" / "gee" / "chirps_2026.csv"
    if not path.exists():
        pytest.skip("CHIRPS 2026 has not been downloaded")
    df = pd.read_csv(path, parse_dates=["date"])
    dates = pd.to_datetime(df["date"]).sort_values()
    assert dates.max() >= pd.Timestamp("2026-03-31")
    assert list(dates) == list(pd.date_range(dates.min(), dates.max(), freq="D"))
    assert df["rain"].isna().sum() == 0


def test_partial_chirps_year_is_not_treated_as_done(tmp_path):
    short = tmp_path / "chirps.nc"
    short.write_bytes(b"x" * 100)
    assert netcdf_is_complete(short, "p05") is False
    csv_path = tmp_path / "katumani_chirps_2004_p05.csv"
    pd.DataFrame({"date": ["2004-01-01"], "rain": [1.0]}).to_csv(csv_path, index=False)
    assert _year_complete(csv_path, 2004) is False


def test_chirps_gee_names_the_missing_config(monkeypatch):
    monkeypatch.setattr("agrisage_data.chirps.load_local", lambda: {})
    with pytest.raises(RuntimeError, match="config/local.yaml"):
        _gee_project()


def test_region_table_uses_milliseconds():
    day = pd.Timestamp("1986-01-01", tz="UTC")
    millis = int(day.timestamp() * 1000)
    rows = [
        ["id", "longitude", "latitude", "time", "precipitation"],
        ["19860101", 37.225, -1.575, millis, 4.5],
    ]
    frame = region_to_frame(rows)
    assert frame.index[0] == pd.Timestamp("1986-01-01")
    assert frame["rain"].iloc[0] == 4.5
    assert frame["latitude"].iloc[0] == -1.575
    assert frame["longitude"].iloc[0] == 37.225
