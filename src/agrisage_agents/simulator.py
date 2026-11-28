"""APSIM wrapper. The body is a stub so the loop can run without APSIM."""

import statistics

from agrisage_agents.schemas import Plan, SimulationResult


def run_plan(plan: Plan, weather_files: list[str] | None = None) -> SimulationResult:
    """TODO: apsimNGpy using data/raw/apsim/katumani_base.apsimx and the 25 SEAS5 member .met files.

    The numbers below are a fixed function of the plan so tests are repeatable. They are not yields.
    """
    del weather_files
    base = 1500.0 + plan.density_per_m2 * 100.0
    yields = [base + index * 10.0 for index in range(25)]
    ordered = sorted(yields)
    return SimulationResult(
        per_member_yields_kg_ha=yields,
        median=float(statistics.median(ordered)),
        p10=ordered[2],
        p90=ordered[22],
        notes="Stub yields. APSIM has not been run.",
    )
