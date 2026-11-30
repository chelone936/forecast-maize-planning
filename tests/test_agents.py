"""Rule check, revision cap, leakage, and one fake season."""

import json

import pytest

from agrisage_agents.coordinator import coordinate
from agrisage_agents.data_access import get_season_context, real_season_weather
from agrisage_agents.llm import FakeLLMClient
from agrisage_agents.rule_check import check_plan
from agrisage_agents.schemas import ForecastSummary, Plan, SeasonContext
from scripts.run_season import load_context, main as run_season_main


def _context() -> SeasonContext:
    return SeasonContext(
        year=2015,
        forecast=ForecastSummary(
            year=2015,
            issued="2015-09-01",
            chance_dry=0.3,
            chance_normal=0.4,
            chance_wet=0.3,
            median_rain_mm=250,
            members=25,
            source="demo",
        ),
    )


def test_rule_check_rejects_density_6():
    plan = Plan(
        variety="Katumani",
        sowing_date="2015-11-01",
        density_per_m2=6,
        fertilizer_n_kg_ha=0,
        rationale="too dense",
    )
    result = check_plan(plan)
    assert result.passed is False
    assert any("4.5" in item for item in result.violations)


def test_coordinator_locks_after_3_rounds():
    record = coordinate(_context(), FakeLLMClient(expert_approved=False), max_rounds=3)
    assert record.decision.action == "lock"
    assert record.decision.iteration == 3
    assert record.simulation is None


def test_fake_season_completes(capsys):
    assert run_season_main(["--year", "2015"]) == 0
    out = capsys.readouterr().out
    assert "Forecast: demo" in out
    assert "Climate brief" in out
    assert "Decision" in out
    assert "Lock." in out
    assert "Saved" in out


def test_demo_revision_fixes_density_6():
    record = coordinate(_context(), FakeLLMClient(revise_density=True))
    assert record.rounds[0].plan.density_per_m2 == 6.0
    assert record.rounds[0].rule_check.passed is False
    assert record.plan.density_per_m2 <= 4.5
    assert record.decision.action == "lock"
    assert record.decision.iteration == 1


def test_missing_forecast_is_labelled_demo(monkeypatch):
    def missing(year):
        raise FileNotFoundError(str(year))

    monkeypatch.setattr("scripts.run_season.get_season_context", missing)
    assert load_context(2015).forecast.source == "demo"


def test_saved_forecast_is_used_when_the_file_exists(tmp_path, monkeypatch):
    folder = tmp_path / "data" / "processed" / "forecasts"
    folder.mkdir(parents=True)
    payload = {
        "year": 2015,
        "issued": "2015-09-01",
        "chance_dry": 0.2,
        "chance_normal": 0.5,
        "chance_wet": 0.3,
        "median_rain_mm": 280,
        "members": 25,
        "source": "seas5",
    }
    (folder / "seas5_2015.json").write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr("agrisage_agents.data_access.ROOT", tmp_path)
    context = get_season_context(2015)
    assert context.forecast.source == "seas5"
    assert context.forecast.median_rain_mm == 280


def test_agents_cannot_request_real_season_weather():
    with pytest.raises(RuntimeError, match="October"):
        real_season_weather(2015)
