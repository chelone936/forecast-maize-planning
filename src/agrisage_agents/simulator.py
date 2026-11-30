"""APSIM wrapper. The body is a stub so the loop can run without a crop simulation."""

import statistics

from agrisage_agents.schemas import Plan, SimulationResult
from agrisage_data.site import apsimx_path


def run_plan(plan: Plan, weather_files: list[str] | None = None) -> SimulationResult:
    """TODO: apsimNGpy on the file named by config/site.yaml `apsimx`, with the 25 SEAS5 member .met files.

    The numbers below are a fixed function of the plan so tests are repeatable. They are not yields.
    """
    del weather_files
    apsimx = apsimx_path()
    if not apsimx.is_file():
        raise FileNotFoundError(f"APSIM file from config/site.yaml apsimx is missing: {apsimx}")
    base = 1500.0 + plan.density_per_m2 * 100.0
    yields = [base + index * 10.0 for index in range(25)]
    ordered = sorted(yields)
    return SimulationResult(
        per_member_yields_kg_ha=yields,
        median=float(statistics.median(ordered)),
        p10=ordered[2],
        p90=ordered[22],
        notes=f"Stub yields. APSIM has not been run. Configured file: {apsimx.name}.",
    )
