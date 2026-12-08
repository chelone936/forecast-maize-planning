"""Run and score provenance fields."""

import json
from pathlib import Path

import pytest

from agrisage_agents.provenance import git_commit, input_hashes_for_year, run_provenance, sha256_file
from agrisage_agents.schemas import Plan
from agrisage_agents.simulator import simulation_db_path
from agrisage_agents.soil_scenario import active_scenario_name
from agrisage_data.site import ROOT


def test_active_soil_is_evaluation():
    assert active_scenario_name() == "evaluation"


def test_sha256_stable(tmp_path):
    path = tmp_path / "x.txt"
    path.write_text("hello", encoding="utf-8")
    assert sha256_file(path) == sha256_file(path)


def test_input_hashes_include_config_files():
    hashes = input_hashes_for_year(2017)
    assert "config/options.csv" in hashes
    assert "config/soil_scenario.yaml" in hashes


def test_run_provenance_has_required_keys():
    prov = run_provenance(2017)
    assert prov["soil_scenario"] == "evaluation"
    assert "apsim_version" in prov
    assert "git_commit" in prov
    assert git_commit() == prov["git_commit"] or prov["git_commit"] == "unknown"
    assert isinstance(prov["input_hashes"], dict)


def test_simulation_db_paths_differ_for_nitrogen():
    base = dict(variety="Katumani", sowing_date="2017-10-15", density_per_m2=4.22, rationale="t")
    p0 = Plan(**base, fertilizer_n_kg_ha=0)
    p120 = Plan(**base, fertilizer_n_kg_ha=120)
    db0 = simulation_db_path(p0, soil_scenario="evaluation")
    db120 = simulation_db_path(p120, soil_scenario="evaluation")
    assert db0 != db120


def test_score_run_uses_active_soil(tmp_path, monkeypatch):
    from agrisage_agents.scoring import score_run_file
    from agrisage_agents.schemas import (
        ClimateBrief,
        CoordinatorDecision,
        ExpertReview,
        ForecastSummary,
        RuleCheckResult,
        RunRecord,
        SeasonContext,
    )

    captured = {}

    def fake_score(plan, year, *, soil_scenario=None):
        captured["soil"] = soil_scenario
        return {"year": year, "yield_kg_ha": 1.0, "harvest_date": "2018-01-01", "plan": plan.model_dump()}

    monkeypatch.setattr("agrisage_agents.scoring.score_locked_plan", fake_score)
    record = RunRecord(
        context=SeasonContext(
            year=2017,
            forecast=ForecastSummary(
                year=2017,
                issued="2017-09-01",
                chance_dry=0.3,
                chance_normal=0.4,
                chance_wet=0.3,
                median_rain_mm=250,
                members=25,
                source="seas5",
            ),
        ),
        brief=ClimateBrief(summary="x", key_numbers={}, confidence="low"),
        plan=Plan(variety="Katumani", sowing_date="2017-10-15", density_per_m2=4.22, fertilizer_n_kg_ha=0, rationale=""),
        rule_check=RuleCheckResult(passed=True),
        expert=ExpertReview(approved=True),
        decision=CoordinatorDecision(action="lock", reason="test", iteration=0),
        soil_scenario="evaluation",
    )
    run_path = tmp_path / "run.json"
    run_path.write_text(record.model_dump_json(), encoding="utf-8")
    score_run_file(run_path, tmp_path / "score.json")
    assert captured["soil"] == "evaluation"