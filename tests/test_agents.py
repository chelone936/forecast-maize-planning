"""Rule check, revision cap, leakage, and one fake season."""

import pytest

from agrisage_agents.coordinator import coordinate
from agrisage_agents.data_access import real_season_weather
from agrisage_agents.llm import FakeLLMClient
from agrisage_agents.rule_check import check_plan
from agrisage_agents.schemas import ForecastSummary, Plan, SeasonContext
from scripts.run_season import main as run_season_main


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
    assert run_season_main(["--year", "2015", "--fake"]) == 0
    out = capsys.readouterr().out
    assert "Climate brief" in out
    assert "Decision" in out
    assert "Lock." in out
    assert "Saved" in out


def test_demo_revision_fixes_density_6(capsys):
    assert run_season_main(["--year", "2015", "--fake", "--demo-revision"]) == 0
    out = capsys.readouterr().out
    assert "6.0 plants/m2" in out
    assert "Failed." in out
    assert "4.0 plants/m2" in out
    assert "Passed." in out
    assert "Lock." in out
    record = coordinate(_context(), FakeLLMClient(revise_density=True))
    assert record.rounds[0].plan.density_per_m2 == 6.0
    assert record.rounds[0].rule_check.passed is False
    assert record.plan.density_per_m2 <= 4.5
    assert record.decision.action == "lock"
    assert record.decision.iteration == 1


def test_agents_cannot_request_real_season_weather():
    with pytest.raises(RuntimeError, match="October"):
        real_season_weather(2015)
