"""Round trip of the APSIM weather writer, and the built Katumani season files when they exist."""

import warnings
from pathlib import Path

import pandas as pd
import pytest

from agrisage_data.met import fill_short_gaps, tav_amp, write_met
from agrisage_data.site import load_site
from agrisage_data.station import read_met
from agrisage_data.weather import real_weather
from scripts.make_met import build_from_disk, check_met, season_span

ROOT = Path(__file__).resolve().parents[1]
EVAL_YEARS = list(range(2017, 2026))
MET_DIR = ROOT / "data" / "processed" / "met"
CHIRPS_GEE = ROOT / "data" / "raw" / "chirps" / "gee"
APSIM_2017_DB = ROOT / "outputs" / "apsim" / "katumani_2017-10-15.db"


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


def test_year_on_disk_builds_a_valid_season_met(tmp_path):
    year = 2001
    try:
        weather = build_from_disk(year)
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    start, end = season_span(year)
    assert weather.index.min() == start
    assert weather.index.max() == end
    raw = real_weather(start, end, corrected=False)
    assert not weather["maxt"].equals(raw["maxt"])
    path = tmp_path / f"katumani_{year}.met"
    lat = float(load_site()["lat"])
    write_met(weather, path, lat)
    df = check_met(path, year, lat)
    assert len(df) == len(pd.date_range(start, end, freq="D"))
    text = path.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "[weather.met.weather]"


def test_built_season_files_are_complete():
    missing = [year for year in EVAL_YEARS if not (MET_DIR / f"katumani_{year}.met").is_file()]
    if missing:
        pytest.skip(f"season met files missing: {missing}")
    lat = float(load_site()["lat"])
    tav_values = []
    amp_values = []
    for year in EVAL_YEARS:
        path = MET_DIR / f"katumani_{year}.met"
        df = check_met(path, year, lat)
        start, end = season_span(year)
        assert df.index.min() == start and df.index.max() == end

        chirps_path = CHIRPS_GEE / f"chirps_{year}.csv"
        if not chirps_path.is_file():
            pytest.fail(f"missing {chirps_path}")
        chirps = pd.read_csv(chirps_path, parse_dates=["date"], index_col="date")
        season_oct_dec = df.loc[f"{year}-10-01":f"{year}-12-31"]
        chirps_oct_dec = chirps.loc[f"{year}-10-01":f"{year}-12-31"]
        met_rain = season_oct_dec["rain"].round(3).sum()
        chirps_rain = float(chirps_oct_dec["rain"].sum())
        assert abs(met_rain - chirps_rain) <= 0.1 + 0.001 * len(season_oct_dec)

        raw = real_weather(start, end, corrected=False)
        offset = float(df["maxt"].mean() - raw["maxt"].mean())
        assert -4.0 <= offset <= -2.0

        tav, amp = tav_amp(df)
        tav_values.append(tav)
        amp_values.append(amp)

    assert len(set(round(v, 3) for v in tav_values)) > 1
    assert len(set(round(v, 3) for v in amp_values)) > 1


def test_real_apsim_2017_yield_and_harvest_date():
    if not APSIM_2017_DB.is_file():
        pytest.skip("2017 APSIM database has not been created")
    from agrisage_agents.simulator import yield_kg_ha

    import sqlite3

    connection = sqlite3.connect(APSIM_2017_DB)
    try:
        tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        assert "HarvestReport" in tables
        rows = connection.execute(
            'SELECT "Clock.Today", GrainWt FROM HarvestReport WHERE GrainWt IS NOT NULL'
        ).fetchall()
    finally:
        connection.close()
    assert rows, "HarvestReport has no grain weight"
    harvest_day = pd.Timestamp(rows[-1][0])
    assert harvest_day <= pd.Timestamp("2018-03-31")
    yield_kg_ha_value = yield_kg_ha(APSIM_2017_DB)
    assert 500 <= yield_kg_ha_value <= 5500