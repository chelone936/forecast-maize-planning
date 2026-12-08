"""Score locked plans with observed weather. Not imported by the coordinator."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from agrisage_agents.economics import net_return_all_scenarios
from agrisage_agents.provenance import run_provenance
from agrisage_agents.schemas import Plan, RunRecord
from agrisage_agents.simulator import harvest_report, models_exe, plan_db_path, run_plan
from agrisage_agents.soil_scenario import active_scenario_name
from agrisage_data.site import ROOT


def attach_economics(payload: dict) -> dict:
    """Add n_kg_ha and net return fields from yield and plan N (no APSIM)."""
    plan = payload.get("plan") or {}
    yield_kg = float(payload["yield_kg_ha"])
    n_kg = float(plan.get("fertilizer_n_kg_ha", 0))
    nets = net_return_all_scenarios(yield_kg, n_kg)
    payload["n_kg_ha"] = n_kg
    payload["net_return_kes_ha"] = nets
    for key, value in nets.items():
        payload[f"net_return_{key}"] = value
    return payload


def economics_missing(payload: dict) -> bool:
    return "net_return_kes_ha" not in payload or "net_return_primary" not in payload


def apsim_version() -> str:
    from agrisage_agents.provenance import apsim_version as _version

    return _version()


def score_locked_plan(plan: Plan, year: int, *, soil_scenario: str | None = None) -> dict:
    if year == 2026:
        raise ValueError("2026 is not scored.")
    soil = soil_scenario if soil_scenario is not None else active_scenario_name()
    met = ROOT / "data" / "processed" / "met" / f"katumani_{year}.met"
    if not met.is_file():
        raise FileNotFoundError(met)
    result = run_plan(plan, weather_files=[str(met)], soil_scenario=soil)
    db_path = plan_db_path(plan, soil_scenario=soil, member_tag="m00")
    harvest_date, yield_kg = harvest_report(db_path)
    sim_yield = float(result.per_member_yields_kg_ha[0])
    if round(sim_yield, 2) != round(yield_kg, 2):
        raise RuntimeError(
            f"Scoring database mismatch: run_plan {sim_yield:.2f} vs {db_path.name} {yield_kg:.2f} kg/ha"
        )
    prov = run_provenance(year)
    prov["soil_scenario"] = soil
    payload = {
        "year": year,
        "plan": plan.model_dump(),
        "yield_kg_ha": round(yield_kg, 2),
        "harvest_date": harvest_date,
        "soil_scenario": soil,
        "apsim_version": prov["apsim_version"],
        "git_commit": prov["git_commit"],
        "input_hashes": prov["input_hashes"],
        "weather_file": str(met.relative_to(ROOT)).replace("\\", "/"),
        "database": str(db_path.relative_to(ROOT)).replace("\\", "/"),
    }
    return attach_economics(payload)


def score_run_file(run_path: Path, dest: Path | None = None) -> Path:
    record = RunRecord.model_validate_json(Path(run_path).read_text(encoding="utf-8"))
    year = int(record.context.year)
    if year == 2026:
        raise ValueError("2026 is not scored.")
    soil = record.soil_scenario or active_scenario_name()
    payload = score_locked_plan(record.plan, year, soil_scenario=soil)
    payload["model"] = record.model_name or "unknown"
    payload["run_file"] = str(Path(run_path).name)
    payload["generation_settings"] = record.generation_settings
    payload["outcome"] = record.outcome
    payload["repeat"] = record.repeat
    out = dest or ROOT / "outputs" / "scores" / f"{Path(run_path).stem}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out