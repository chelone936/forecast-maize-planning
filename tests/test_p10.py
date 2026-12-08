"""p10 yield gate and member weather leakage."""

from pathlib import Path

import pandas as pd
import pytest

from agrisage_agents.p10_check import evaluate
from agrisage_agents.schemas import SimulationResult
from agrisage_agents import simulator


def test_p10_rule_flags_low_ensemble(monkeypatch):
    low = [1000.0 + index for index in range(25)]
    ordered = sorted(low)
    result = SimulationResult(
        per_member_yields_kg_ha=low,
        median=ordered[12],
        p10=ordered[2],
        p90=ordered[22],
        notes="stub low",
    )
    monkeypatch.setattr("agrisage_agents.p10_check.load_reference_yields", lambda year: [3000.0] * 25)
    ok, ref_p10, plan_p10 = evaluate(2017, result)
    assert ok is False
    assert plan_p10 < 0.9 * ref_p10


def test_stub_returns_25_distinct_yields():
    from agrisage_agents.schemas import Plan

    plan = Plan(
        variety="Katumani",
        sowing_date="2017-10-15",
        density_per_m2=4.22,
        fertilizer_n_kg_ha=0,
        rationale="stub",
    )
    result = simulator.run_plan(plan, [f"m{i}" for i in range(25)], stub=True)
    assert len(result.per_member_yields_kg_ha) == 25
    assert len(set(result.per_member_yields_kg_ha)) == 25


def test_member_met_has_no_observed_rain_after_issue():
    path = Path("data/processed/met/seas5/2017/member_00.met")
    if not path.is_file():
        pytest.skip("member met files not built")
    from agrisage_data.seas5 import daily_path, monthly_correct_daily, observed_by_year, season_observed
    from agrisage_data.station import read_met

    observed = season_observed(2017)
    daily = pd.read_csv(daily_path(2017), parse_dates=["date"])
    years = sorted({int(p.stem.split("_")[1]) for p in Path("data/processed/forecasts").glob("seas5_*_daily.csv")})
    obs_years = observed_by_year([y for y in range(2017, 2026)])
    daily_by_year = {y: pd.read_csv(daily_path(y), parse_dates=["date"]) for y in years}
    corrected, _, _ = monthly_correct_daily(2017, daily, daily_by_year, obs_years)
    member = corrected.loc[corrected["member"] == 0].set_index("date").sort_index()
    met = read_met(path)
    sep = pd.Timestamp("2017-09-01")
    window = met.index[(met.index >= sep) & (met.index.year == 2017)]
    for date in window:
        fc_rain = float(member.loc[date, "rain"])
        assert met.loc[date, "rain"] == pytest.approx(fc_rain, rel=1e-3, abs=0.01)
        obs_rain = float(observed.loc[date, "rain"])
        if obs_rain != fc_rain:
            assert date >= sep