"""Rule check, revision cap, leakage, and one fake season."""

import json
import sqlite3

import pytest

from agrisage_agents.coordinator import coordinate
from agrisage_agents.data_access import get_season_context, real_season_weather
from agrisage_agents.llm import FakeLLMClient
from agrisage_agents.rule_check import check_plan
from agrisage_agents.schemas import ForecastSummary, Plan, SeasonContext
from agrisage_agents.simulator import models_exe, write_plan_file, yield_kg_ha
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


def test_rule_check_rejects_density_6_2():
    plan = Plan(
        variety="Katumani",
        sowing_date="2017-11-01",
        density_per_m2=6.2,
        fertilizer_n_kg_ha=0,
        rationale="too dense",
    )
    result = check_plan(plan)
    assert result.passed is False
    assert any("density" in item for item in result.violations)


def test_rule_check_rejects_wrong_sowing_year():
    plan = Plan(
        variety="Katumani",
        sowing_date="2024-11-01",
        density_per_m2=4.22,
        fertilizer_n_kg_ha=0,
        rationale="wrong year",
    )
    assert check_plan(plan, season_year=2017).passed is False


def test_rule_check_rejects_sowing_before_window():
    plan = Plan(
        variety="Katumani",
        sowing_date="2017-10-10",
        density_per_m2=2.18,
        fertilizer_n_kg_ha=0,
        rationale="early",
    )
    assert check_plan(plan).passed is False


def test_rule_check_rejects_sowing_after_window():
    plan = Plan(
        variety="Katumani",
        sowing_date="2017-12-01",
        density_per_m2=2.18,
        fertilizer_n_kg_ha=0,
        rationale="late",
    )
    assert check_plan(plan).passed is False


def test_rule_check_accepts_valid_plan_and_zero_fertilizer():
    plan = Plan(
        variety="Katumani",
        sowing_date="2017-11-15",
        density_per_m2=4.22,
        fertilizer_n_kg_ha=0.0,
        rationale="ok",
    )
    assert check_plan(plan).passed is True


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
    record = coordinate(_context(), FakeLLMClient(expert_approved=False), max_rounds=3, simulator_mode="stub")
    assert record.decision.action == "lock"
    assert record.decision.iteration == 3
    assert record.simulation is not None
    assert record.outcome == "locked"


def test_fake_season_completes(capsys):
    assert run_season_main(["--year", "2015", "--simulator", "stub"]) == 0
    out = capsys.readouterr().out
    assert "LLM: canned" in out
    assert "Forecast: demo" in out
    assert "Climate brief" in out
    assert "Decision" in out
    assert "Lock." in out
    assert "Saved" in out


def test_demo_revision_fixes_density_6():
    record = coordinate(_context(), FakeLLMClient(revise_density=True), simulator_mode="stub")
    assert record.rounds[0].plan.density_per_m2 == 6.0
    assert record.rounds[0].rule_check.passed is False
    assert record.plan.density_per_m2 in {1.1, 2.18, 4.22}
    assert record.decision.action == "lock"
    assert record.decision.iteration == 1


def test_missing_forecast_is_labelled_demo(monkeypatch):
    def missing(year):
        raise FileNotFoundError(str(year))

    monkeypatch.setattr("scripts.run_season.get_season_context", missing)
    assert load_context(2015).forecast.source == "demo"


def test_season_run_records_seas5_when_summary_on_disk(tmp_path, monkeypatch):
    folder = tmp_path / "data" / "processed" / "forecasts"
    folder.mkdir(parents=True)
    payload = {
        "forecast": {
            "year": 2015,
            "issued": "2015-09-01",
            "chance_dry": 0.2,
            "chance_normal": 0.5,
            "chance_wet": 0.3,
            "median_rain_mm": 280,
            "members": 25,
            "source": "seas5",
        }
    }
    (folder / "seas5_2015.json").write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr("agrisage_agents.data_access.ROOT", tmp_path)
    monkeypatch.setattr("scripts.run_season.ROOT", tmp_path)
    assert run_season_main(["--year", "2015", "--simulator", "stub"]) == 0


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


def test_climate_prompt_has_no_sentinel_on_or_after_issue(tmp_path, monkeypatch):
    folder = tmp_path / "data" / "processed"
    (folder / "forecasts").mkdir(parents=True)
    (folder / "sentinel").mkdir(parents=True)
    payload = {"forecast": {"year": 2017, "issued": "2017-09-01", "chance_dry": 0.3, "chance_normal": 0.4, "chance_wet": 0.3, "median_rain_mm": 250, "members": 25, "source": "seas5"}}
    (folder / "forecasts" / "seas5_2017.json").write_text(json.dumps(payload), encoding="utf-8")
    (folder / "sentinel" / "s2_ndvi_x.csv").write_text(
        "date,ndvi\n2017-08-15,0.4\n2017-09-02,0.9\n", encoding="utf-8"
    )
    monkeypatch.setattr("agrisage_agents.data_access.ROOT", tmp_path)
    monkeypatch.setattr("agrisage_agents.sentinel_summary.ROOT", tmp_path)
    context = get_season_context(2017)
    assert context.pre_season_obs is not None
    assert context.pre_season_obs["ndvi"]["latest_date"] == "2017-08-15"
    assert "2017-09-02" not in json.dumps(context.pre_season_obs)


def test_agents_cannot_request_real_season_weather():
    with pytest.raises(RuntimeError, match="October"):
        real_season_weather(2015)


def _plan() -> Plan:
    return Plan(
        variety="Katumani",
        sowing_date="2017-11-15",
        density_per_m2=2.18,
        fertilizer_n_kg_ha=0,
        rationale="test",
    )


def _apsimx() -> dict:
    return {
        "$type": "Models.Core.Simulations, Models",
        "Name": "Simulations",
        "Children": [
            {"$type": "Models.Storage.DataStore, Models", "Name": "DataStore", "Children": []},
            {
                "$type": "Models.Core.Simulation, Models",
                "Name": "JMW2Katumani",
                "Children": [
                    {"Name": "Weather", "FileName": "old.met"},
                    {"Name": "clock", "Start": "1988-01-01T00:00:00", "End": "1988-09-30T00:00:00"},
                    {
                        "Name": "Field",
                        "Children": [
                            {"Name": "Sowing", "OperationsList": []},
                            {"Name": "NRate", "OperationsList": []},
                        ],
                    },
                ],
            },
        ],
    }


def test_plan_file_sets_variety_sowing_density_nitrogen_and_met(tmp_path):
    source = tmp_path / "Maize.apsimx"
    source.write_text(json.dumps(_apsimx()), encoding="utf-8")
    dest = tmp_path / "plan.apsimx"
    write_plan_file(source, dest, _plan(), tmp_path / "katumani_2017.met", soil_scenario="experiment")
    edited = json.loads(dest.read_text(encoding="utf-8"))
    names = [child["Name"] for child in edited["Children"]]
    assert names == ["DataStore", "JMW2Katumani"]
    simulation = edited["Children"][1]
    assert simulation["Children"][0]["FileName"].endswith("katumani_2017.met")
    assert simulation["Children"][1]["Start"] == "2017-01-01T00:00:00"
    assert simulation["Children"][1]["End"] == "2018-03-31T00:00:00"
    sowing = simulation["Children"][2]["Children"][0]["OperationsList"][0]
    nitrogen = simulation["Children"][2]["Children"][1]["OperationsList"][0]
    assert 'cultivar:"Katumani"' in sowing["Action"]
    assert "population:2.18" in sowing["Action"]
    assert sowing["Date"] == "2017-11-15"
    assert 'Apply(0, "NH4NO3N", 10)' in nitrogen["Action"]


def test_yield_is_read_from_grain_weight(tmp_path):
    db_path = tmp_path / "plan.db"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE HarvestReport (GrainWt REAL)")
    connection.execute("INSERT INTO HarvestReport (GrainWt) VALUES (250.5)")
    connection.commit()
    connection.close()
    assert yield_kg_ha(db_path) == 2505.0


def test_missing_apsim_bin_names_the_setting(monkeypatch):
    monkeypatch.setattr("agrisage_agents.simulator.load_local", lambda: {})
    with pytest.raises(RuntimeError, match="apsim_bin"):
        models_exe()
