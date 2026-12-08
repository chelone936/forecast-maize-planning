"""Score locked plans with observed weather. Not imported by the coordinator."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from agrisage_agents.schemas import Plan, RunRecord
from agrisage_agents.simulator import harvest_report, models_exe, plan_db_path, run_plan
from agrisage_data.site import ROOT


def apsim_version() -> str:
    try:
        completed = subprocess.run(
            [str(models_exe()), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if completed.returncode == 0:
            return (completed.stdout or completed.stderr or "").strip().splitlines()[0]
    except Exception:
        pass
    return "unknown"


def score_locked_plan(plan: Plan, year: int, *, soil_scenario: str = "evaluation") -> dict:
    if year == 2026:
        raise ValueError("2026 is not scored.")
    met = ROOT / "data" / "processed" / "met" / f"katumani_{year}.met"
    if not met.is_file():
        raise FileNotFoundError(met)
    run_plan(plan, weather_files=[str(met)], soil_scenario=soil_scenario)
    db_path = plan_db_path(plan).with_suffix(".db")
    harvest_date, yield_kg = harvest_report(db_path)
    return {
        "year": year,
        "plan": plan.model_dump(),
        "yield_kg_ha": round(yield_kg, 2),
        "harvest_date": harvest_date,
        "soil_scenario": soil_scenario,
        "apsim_version": apsim_version(),
        "weather_file": str(met.relative_to(ROOT)).replace("\\", "/"),
        "database": str(db_path.relative_to(ROOT)).replace("\\", "/"),
    }


def score_run_file(run_path: Path, dest: Path | None = None) -> Path:
    record = RunRecord.model_validate_json(Path(run_path).read_text(encoding="utf-8"))
    year = int(record.context.year)
    if year == 2026:
        raise ValueError("2026 is not scored.")
    payload = score_locked_plan(record.plan, year, soil_scenario="evaluation")
    payload["model"] = record.model_name or "unknown"
    payload["run_file"] = str(Path(run_path).name)
    out = dest or ROOT / "outputs" / "scores" / f"{Path(run_path).stem}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out