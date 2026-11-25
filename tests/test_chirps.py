"""Point extraction from a tiny CHIRPS-like file, so the big download is not required."""

import numpy as np
import pandas as pd
import xarray as xr

from agrisage_data.chirps import extract_point, region_to_frame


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
