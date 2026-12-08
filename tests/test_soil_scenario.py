"""Evaluation soil scenario applied in write_plan_file."""

import json

import pytest

from agrisage_agents.schemas import Plan
from agrisage_agents.simulator import write_plan_file, yield_kg_ha
from agrisage_data.site import ROOT


def _plan() -> Plan:
    return Plan(
        variety="Katumani",
        sowing_date="2017-10-15",
        density_per_m2=4.22,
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
                            {"Name": "SurfaceOrganicMatter", "InitialResidueMass": 500.0},
                            {
                                "Name": "soil",
                                "Children": [
                                    {"Name": "Organic", "Carbon": [1.2, 1.0, 0.5], "FOM": [100.0, 80.0, 50.0]},
                                    {"Name": "NO3", "InitialValues": [5.0, 7.0, 2.0]},
                                    {"Name": "NH4", "InitialValues": [1.7, 1.8, 1.5]},
                                ],
                            },
                            {"Name": "Sowing", "OperationsList": []},
                            {"Name": "NRate", "OperationsList": []},
                        ],
                    },
                ],
            },
        ],
    }


def test_evaluation_soil_changes_residue_carbon_and_fom(tmp_path):
    source = tmp_path / "Maize.apsimx"
    source.write_text(json.dumps(_apsimx()), encoding="utf-8")
    dest = tmp_path / "eval.apsimx"
    write_plan_file(source, dest, _plan(), tmp_path / "katumani_2017.met", soil_scenario="evaluation")
    edited = json.loads(dest.read_text(encoding="utf-8"))
    simulation = edited["Children"][1]
    field = simulation["Children"][2]
    residue = next(c for c in field["Children"] if c["Name"] == "SurfaceOrganicMatter")
    soil = next(c for c in field["Children"] if c["Name"] == "soil")
    organic = next(c for c in soil["Children"] if c["Name"] == "Organic")
    assert residue["InitialResidueMass"] == 0.0
    assert organic["Carbon"][0] == pytest.approx(1.2 * 0.28)
    assert organic["FOM"][0] == 0.0


def test_experiment_soil_keeps_inherited_values(tmp_path):
    source = tmp_path / "Maize.apsimx"
    source.write_text(json.dumps(_apsimx()), encoding="utf-8")
    dest = tmp_path / "exp.apsimx"
    write_plan_file(source, dest, _plan(), tmp_path / "katumani_2017.met", soil_scenario="experiment")
    edited = json.loads(dest.read_text(encoding="utf-8"))
    simulation = edited["Children"][1]
    field = simulation["Children"][2]
    residue = next(c for c in field["Children"] if c["Name"] == "SurfaceOrganicMatter")
    soil = next(c for c in field["Children"] if c["Name"] == "soil")
    organic = next(c for c in soil["Children"] if c["Name"] == "Organic")
    assert residue["InitialResidueMass"] == 500.0
    assert organic["Carbon"][0] == 1.2
    assert organic["FOM"][0] == 100.0


def test_evaluation_soil_n120_beats_n0_on_2017():
    n0 = ROOT / "outputs" / "apsim" / "soil_eval" / "eval_2017_n0.db"
    n120 = ROOT / "outputs" / "apsim" / "soil_eval" / "eval_2017_n120.db"
    if not n0.is_file() or not n120.is_file():
        pytest.skip("evaluation soil reference databases not built")
    y0 = yield_kg_ha(n0)
    y120 = yield_kg_ha(n120)
    assert y120 >= 1.2 * y0