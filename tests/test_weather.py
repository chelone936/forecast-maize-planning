"""Station offsets bring POWER back to the Katumani gauge on 1986–1988."""

import pandas as pd

from agrisage_data.site import ROOT
from agrisage_data.station import read_met
from agrisage_data.weather import month_offsets, real_weather


def test_offsets_remove_the_mean_bias():
    station = read_met(ROOT / "data" / "raw" / "apsim" / "KATUMANI.MET")
    weather = real_weather(1986, 1988, corrected=True)
    renamed = station[["radn", "maxt", "mint"]].rename(columns=lambda name: f"{name}_station")
    both = weather.join(renamed).dropna()
    for name in ("radn", "maxt", "mint"):
        assert abs(float((both[name] - both[f"{name}_station"]).mean())) < 0.05


def test_corrected_differs_from_raw_by_the_monthly_offsets():
    raw = real_weather(1986, 1988, corrected=False)
    fixed = real_weather(1986, 1988, corrected=True)
    offsets = month_offsets()
    for name in ("radn", "maxt", "mint"):
        expected = pd.Series(fixed.index.month.map(offsets[name]), index=fixed.index)
        pd.testing.assert_series_equal(fixed[name] - raw[name], expected, check_names=False)
    pd.testing.assert_series_equal(fixed["rain"], raw["rain"], check_names=False)


def test_no_missing_values_and_mint_below_maxt():
    weather = real_weather(1986, 1988, corrected=True)
    assert weather[["radn", "maxt", "mint", "rain"]].isna().sum().sum() == 0
    order = weather.index[weather["mint"] >= weather["maxt"]]
    assert list(order) == []
    study = real_weather(2001, 2024, corrected=True)
    assert study[["radn", "maxt", "mint"]].isna().sum().sum() == 0
    study_order = study.index[study["mint"] >= study["maxt"]]
    assert list(study_order) == []
    assert (study["radn"] < 0).sum() == 0
