"""Scoring is separate from the planning coordinator."""

from pathlib import Path

import pytest

from agrisage_agents.schemas import Plan, RunRecord, SeasonContext, ForecastSummary, CoordinatorDecision, ClimateBrief, ExpertReview, RuleCheckResult
from agrisage_agents.scoring import score_locked_plan, score_run_file
from agrisage_agents.simulator import harvest_report, plan_db_path, run_plan
from agrisage_data.site import ROOT


def test_coordinator_does_not_import_scoring():
    text = (ROOT / "src" / "agrisage_agents" / "coordinator.py").read_text(encoding="utf-8")
    assert "scoring" not in text
    assert "score_run" not in text


def test_scoring_twice_gives_same_yield():
    db = ROOT / "outputs" / "apsim" / "katumani_2017-10-15.db"
    if not db.is_file():
        pytest.skip("no APSIM reference database")
    try:
        from agrisage_agents.simulator import models_exe

        models_exe()
    except RuntimeError:
        pytest.skip("APSIM not configured")
    plan = Plan(
        variety="Katumani",
        sowing_date="2017-10-15",
        density_per_m2=4.22,
        fertilizer_n_kg_ha=0,
        rationale="score check",
    )
    met = str(ROOT / "data" / "processed" / "met" / "katumani_2017.met")
    if not Path(met).is_file():
        pytest.skip("missing season met")
    run_plan(plan, [met], soil_scenario="evaluation")
    _, y1 = harvest_report(db)
    run_plan(plan, [met], soil_scenario="evaluation")
    _, y2 = harvest_report(db)
    assert y1 == pytest.approx(y2)


def test_score_run_refuses_2026(tmp_path):
    record = RunRecord(
        context=SeasonContext(
            year=2026,
            forecast=ForecastSummary(
                year=2026,
                issued="2026-09-01",
                chance_dry=0.3,
                chance_normal=0.4,
                chance_wet=0.3,
                median_rain_mm=250,
                members=25,
                source="seas5",
            ),
        ),
        brief=ClimateBrief(summary="x", key_numbers={}, confidence="low"),
        plan=Plan(variety="Katumani", sowing_date="2026-10-15", density_per_m2=2.18, fertilizer_n_kg_ha=0, rationale=""),
        rule_check=RuleCheckResult(passed=True),
        expert=ExpertReview(approved=True),
        decision=CoordinatorDecision(action="lock", reason="test", iteration=0),
    )
    path = tmp_path / "2026_test.json"
    path.write_text(record.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="2026"):
        score_run_file(path, tmp_path / "out.json")