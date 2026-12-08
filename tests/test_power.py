"""NASA POWER download for the years that overlap the station file."""

from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
POWER = ROOT / "data" / "raw" / "power" / "katumani_power_19860101_19881231.csv"


def test_power_check_years_look_like_katumani():
    if not POWER.exists():
        pytest.skip("POWER check-year file has not been downloaded")
    df = pd.read_csv(POWER, parse_dates=["date"])
    assert df[["radn", "maxt", "mint", "rain_power"]].isna().sum().sum() == 0
    assert df["maxt"].between(20, 32).mean() > 0.8
    assert df["mint"].between(8, 18).mean() > 0.8
    assert df["radn"].between(5, 30).mean() > 0.8


def test_power_from_2025_has_every_day_through_march_2026():
    matches = sorted((ROOT / "data" / "raw" / "power").glob("katumani_power_20250101_*.csv"))
    if not matches:
        pytest.skip("POWER from 2025 has not been downloaded")
    df = pd.read_csv(matches[-1], parse_dates=["date"])
    dates = pd.to_datetime(df["date"]).sort_values()
    assert dates.max() >= pd.Timestamp("2026-03-31")
    assert list(dates) == list(pd.date_range(dates.min(), dates.max(), freq="D"))
    assert df[["radn", "maxt", "mint", "rain_power"]].isna().sum().sum() == 0


def test_power_study_years_have_every_day():
    path = ROOT / "data" / "raw" / "power" / "katumani_power_20010101_20241231.csv"
    if not path.exists():
        pytest.skip("POWER study-year file has not been downloaded")
    df = pd.read_csv(path, parse_dates=["date"])
    assert len(df) == 8766
    assert df[["radn", "maxt", "mint", "rain_power"]].isna().sum().sum() == 0

