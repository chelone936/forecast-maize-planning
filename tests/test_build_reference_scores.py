"""Reference build: observed met does not require SEAS5 members."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from agrisage_agents.schemas import Plan
from scripts import build_reference_scores as brs


def _score_stub(plan: Plan, year: int, *, soil_scenario=None) -> dict:
    return {
        "year": year,
        "plan": plan.model_dump(),
        "yield_kg_ha": 100.0,
        "harvest_date": f"{year + 1}-02-01",
        "soil_scenario": soil_scenario or "evaluation",
        "apsim_version": "test",
        "git_commit": "test",
        "input_hashes": {"config/options.csv": "x"},
    }


def test_fixed_grid_without_members(tmp_path, monkeypatch):
    scores = tmp_path / "outputs" / "scores"
    (scores / "fixed").mkdir(parents=True)
    (scores / "grid").mkdir(parents=True)
    met_dir = tmp_path / "data" / "processed" / "met"
    met_dir.mkdir(parents=True)
    (met_dir / "katumani_2025.met").write_text("dummy", encoding="utf-8")

    monkeypatch.setattr(brs, "ROOT", tmp_path)
    monkeypatch.setattr(brs, "member_weather_paths", MagicMock(side_effect=FileNotFoundError("no members")))
    monkeypatch.setattr(brs, "member_cache_valid", lambda y: False)
    monkeypatch.setattr(brs, "cell_json_valid", lambda path, year: False)
    monkeypatch.setattr(brs, "score_locked_plan", _score_stub)
    monkeypatch.setattr(brs, "active_scenario_name", lambda: "evaluation")

    brs.score_year_reference(2025, skip_grid=False)

    assert (scores / "fixed" / "fixed_2025.json").is_file()
    assert (scores / "fixed" / "fixed_experiment_sensitivity_2025.json").is_file()
    grid_files = list((scores / "grid").glob("2025_*.json"))
    assert len(grid_files) == len(brs.SOW_MD) * len(brs.DENSITIES) * len(brs.NITROGEN)
    assert not (scores / "reference_fixed_members_2025.json").is_file()


def test_member_cache_built_when_members_exist(tmp_path, monkeypatch):
    scores = tmp_path / "outputs" / "scores"
    (scores / "fixed").mkdir(parents=True)
    (scores / "grid").mkdir(parents=True)
    met_dir = tmp_path / "data" / "processed" / "met"
    met_dir.mkdir(parents=True)
    (met_dir / "katumani_2017.met").write_text("dummy", encoding="utf-8")

    scores = tmp_path / "outputs" / "scores"
    scores.mkdir(parents=True, exist_ok=True)
    cache_path = scores / "reference_fixed_members_2017.json"
    built = {"calls": 0}

    def fake_build(year: int) -> None:
        built["calls"] += 1
        cache_path.write_text(json.dumps({"yields_kg_ha": [1.0] * 25}) + "\n", encoding="utf-8")

    monkeypatch.setattr(brs, "ROOT", tmp_path)
    monkeypatch.setattr(brs, "member_weather_paths", MagicMock(return_value=[Path("m.met")] * 25))
    monkeypatch.setattr(brs, "member_cache_valid", lambda y: False)
    monkeypatch.setattr(brs, "build_member_cache", fake_build)
    monkeypatch.setattr(brs, "cell_json_valid", lambda path, year: True)
    monkeypatch.setattr(brs, "score_locked_plan", _score_stub)

    brs.try_build_member_cache(2017)
    assert built["calls"] == 1


def test_rebuild_csvs_aggregates_all_years(tmp_path, monkeypatch):
    scores = tmp_path / "outputs" / "scores"
    fixed_dir = scores / "fixed"
    grid_dir = scores / "grid"
    fixed_dir.mkdir(parents=True)
    grid_dir.mkdir(parents=True)
    for year in (2017, 2025):
        (fixed_dir / f"fixed_{year}.json").write_text(
            json.dumps({"year": year, "yield_kg_ha": float(year), "tag": "fixed"}) + "\n",
            encoding="utf-8",
        )
        (grid_dir / f"{year}_10-15_d4p22_n0.json").write_text(
            json.dumps({"year": year, "yield_kg_ha": float(year) + 100, "cell_id": f"{year}_10-15_d4p22_n0"})
            + "\n",
            encoding="utf-8",
        )
    monkeypatch.setattr(brs, "ROOT", tmp_path)
    brs.rebuild_reference_csvs(scores)
    grid_csv = scores / "reference_grid.csv"
    assert grid_csv.is_file()
    import pandas as pd

    frame = pd.read_csv(grid_csv)
    assert set(frame["year"].astype(int)) == {2017, 2025}