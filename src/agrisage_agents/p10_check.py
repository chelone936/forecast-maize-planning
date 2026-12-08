"""Compare plan ensemble p10 to the fixed reference under the same member weather."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from agrisage_agents.schemas import Plan, SimulationResult
from agrisage_agents.soil_scenario import active_scenario_name
from agrisage_data.site import ROOT

P10_FRACTION = 0.9


def fixed_reference_plan(year: int) -> Plan:
    return Plan(
        variety="Katumani",
        sowing_date=f"{year}-10-15",
        density_per_m2=4.22,
        fertilizer_n_kg_ha=0,
        rationale="fixed reference for p10",
    )


def member_weather_paths(year: int) -> list[Path]:
    folder = ROOT / "data" / "processed" / "met" / "seas5" / str(year)
    paths = sorted(folder.glob("member_*.met"))
    if len(paths) != 25:
        raise FileNotFoundError(
            f"Expected 25 member weather files in {folder.relative_to(ROOT)}; found {len(paths)}."
        )
    return paths


def cache_path(year: int) -> Path:
    return ROOT / "outputs" / "scores" / f"reference_fixed_members_{year}.json"


def load_reference_yields(year: int) -> list[float]:
    path = cache_path(year)
    if path.is_file():
        payload = json.loads(path.read_text(encoding="utf-8"))
        from agrisage_agents.provenance import hashes_match

        yields = [float(v) for v in payload["yields_kg_ha"]]
        if len(yields) == 25 and all(v > 0 for v in yields) and hashes_match(payload.get("input_hashes") or {}, year):
            if payload.get("soil_scenario") == active_scenario_name():
                return yields
    from agrisage_agents import simulator

    paths = [str(p) for p in member_weather_paths(year)]
    plan = fixed_reference_plan(year)
    result = simulator.run_plan(plan, paths, soil_scenario=active_scenario_name())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"year": year, "yields_kg_ha": result.per_member_yields_kg_ha, "p10": result.p10}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return result.per_member_yields_kg_ha


def linear_p10(values: list[float]) -> float:
    return float(np.percentile(np.asarray(values, dtype=float), 10, method="linear"))


def evaluate(year: int, simulation: SimulationResult) -> tuple[bool, float, float]:
    reference = load_reference_yields(year)
    ref_p10 = linear_p10(reference)
    plan_p10 = float(simulation.p10)
    passed = plan_p10 >= P10_FRACTION * ref_p10
    return passed, ref_p10, plan_p10