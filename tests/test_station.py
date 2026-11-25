"""Station file totals for the three years that overlap the Katumani record."""

from pathlib import Path

import pandas as pd
import pytest

from agrisage_data.checks import month_sum, round_mm, season_sum, year_slice
from agrisage_data.station import read_met

ROOT = Path(__file__).resolve().parents[1]
MET = ROOT / "data" / "raw" / "apsim" / "KATUMANI.MET"

EXPECTED = {
    1986: {"mam": 321, "ond": 309, "year": 696, "wet": 65},
    1987: {"mam": 119, "ond": 105, "year": 333, "wet": 38},
    1988: {"mam": 339, "ond": 322, "year": 796, "wet": 81},
}


@pytest.fixture(scope="module")
def station():
    return read_met(MET)


def test_season_totals(station):
    for year, expect in EXPECTED.items():
        rain = year_slice(station["rain"], year)
        assert round_mm(season_sum(station["rain"], year, [3, 4, 5])) == expect["mam"]
        assert round_mm(season_sum(station["rain"], year, [10, 11, 12])) == expect["ond"]
        assert round_mm(float(rain.sum())) == expect["year"]
        assert int((rain > 1).sum()) == expect["wet"]


def test_monthly_means_and_radiation(station):
    years = (1986, 1987, 1988)
    oct_mean = sum(month_sum(station["rain"], y, 10) for y in years) / 3
    nov_mean = sum(month_sum(station["rain"], y, 11) for y in years) / 3
    dec_mean = sum(month_sum(station["rain"], y, 12) for y in years) / 3
    radn = station.loc[pd.Timestamp("1986-01-01"):pd.Timestamp("1988-12-31"), "radn"].mean()
    assert oct_mean == pytest.approx(12, abs=1)
    assert nov_mean == pytest.approx(131, abs=1)
    assert dec_mean == pytest.approx(102, abs=1)
    assert radn == pytest.approx(19.3, abs=0.15)
