"""Round trip of the APSIM weather writer, and the built Katumani file when it exists."""

import warnings
from pathlib import Path

import pandas as pd
import pytest

from agrisage_data.met import fill_short_gaps, tav_amp, write_met
from agrisage_data.site import load_site
from agrisage_data.station import read_met
from agrisage_data.weather import real_weather
from scripts.make_met import build_from_disk, check_met

ROOT = Path(__file__).resolve().parents[1]
BUILT = ROOT / "data" / "processed" / "met" / "katumani_2001_2024.met"


def test_three_day_gap_is_filled_and_a_longer_gap_is_not():
    dates = pd.date_range("2001-06-01", "2001-06-10", freq="D")
    df = pd.DataFrame({"radn": 10.0, "maxt": 25.0, "mint": 14.0, "rain": 0.0}, index=dates)
    short = df.copy()
    short.iloc[2:5, :] = pd.NA
    filled = fill_short_gaps(short)
    assert filled.isna().sum().sum() == 0
    long = df.copy()
    long.iloc[2:6, :] = pd.NA
    with pytest.raises(RuntimeError):
        fill_short_gaps(long)


def test_write_read_round_trip(tmp_path):
    dates = pd.date_range("2001-01-01", "2001-03-01", freq="D")
    df = pd.DataFrame(
        {
            "radn": 18.5,
            "maxt": 27.0,
            "mint": 14.0,
            "rain": 0.0,
        },
        index=dates,
    )
    df.index.name = "date"
    df.iloc[10, df.columns.get_loc("rain")] = 12.5
    path = tmp_path / "sample.met"
    write_met(df, path, lat=-1.58)
    got = read_met(path)
    pd.testing.assert_frame_equal(got, df, check_freq=False, atol=1e-3, rtol=0)


def test_year_on_disk_builds_a_valid_met(tmp_path):
    year = 2001
    weather = build_from_disk(year)
    raw = real_weather(year, year, corrected=False)
    assert not weather["maxt"].equals(raw["maxt"])
    path = tmp_path / f"katumani_{year}.met"
    lat = float(load_site()["lat"])
    write_met(weather, path, lat)
    df = check_met(path, year, lat)
    assert len(df) == 365
    text = path.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "[weather.met.weather]"


def test_built_file_is_complete():
    if not BUILT.exists():
        pytest.skip("katumani_2001_2024.met has not been built")
    df = read_met(BUILT)
    expected = pd.date_range("2001-01-01", "2024-12-31", freq="D")
    missing = expected.difference(df.index)
    assert len(missing) == 0
    assert not df.isna().any().any()
    tav, amp = tav_amp(df)
    if abs(tav - 19.1) > 1.5:
        warnings.warn(
            f"FLAG: tav {tav:.2f} C differs from the station value 19.1 by more than 1.5 C. amp is {amp:.2f} C.",
            stacklevel=2,
        )
    assert amp > 0
