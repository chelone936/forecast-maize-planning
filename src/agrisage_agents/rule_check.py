"""Check a plan against options.csv. This is code, not a model."""

from pathlib import Path

import pandas as pd

from agrisage_data.site import ROOT
from agrisage_agents.schemas import Plan, RuleCheckResult

# Written project limit. APSIM matched the 1988 trial only up to about 4 plants/m2.
DENSITY_CAP = 4.5


def load_options(path: Path | None = None) -> dict[str, list[str]]:
    path = path or ROOT / "config" / "options.csv"
    table = pd.read_csv(path, comment="#", dtype=str).fillna("")
    allowed = {}
    for row in table.itertuples(index=False):
        values = [part.strip() for part in str(row.allowed_values).split("|") if part.strip()]
        allowed[str(row.option)] = values
    return allowed


def options_text(path: Path | None = None) -> str:
    return (path or ROOT / "config" / "options.csv").read_text(encoding="utf-8")


def _month_day(sowing_date: str) -> str:
    """Calendar month-day from YYYY-MM-DD, zero-padded for sorting."""
    year, month, day = str(sowing_date).split("-")
    return f"{int(month):02d}-{int(day):02d}"


def _float_allowed(values: list[str]) -> set[float]:
    return {float(v) for v in values}


def check_plan(plan: Plan, path: Path | None = None, *, season_year: int | None = None) -> RuleCheckResult:
    """Density is always capped at 4.5 plants/m2. Other fields follow options.csv when listed."""
    allowed = load_options(path)
    violations = []
    sow_parts = str(plan.sowing_date).split("-")
    if len(sow_parts) != 3:
        violations.append(f"sowing date {plan.sowing_date!r} must be YYYY-MM-DD")
    elif season_year is not None:
        try:
            if int(sow_parts[0]) != int(season_year):
                violations.append(
                    f"sowing date {plan.sowing_date} is not in season year {season_year}"
                )
        except (TypeError, ValueError):
            violations.append(f"sowing date {plan.sowing_date!r} is not a valid YYYY-MM-DD")
    if plan.density_per_m2 > DENSITY_CAP:
        violations.append(f"density {plan.density_per_m2} is above 4.5 plants/m2")

    densities = allowed.get("plant_density") or []
    if densities and float(plan.density_per_m2) not in _float_allowed(densities):
        violations.append(f"density {plan.density_per_m2} is not in options.csv")

    varieties = allowed.get("variety") or []
    if varieties and plan.variety not in varieties:
        violations.append(f"variety {plan.variety} is not in options.csv")

    window = allowed.get("sowing_date") or []
    if len(window) >= 2 and len(sow_parts) == 3:
        start, end = window[0], window[1]
        md = _month_day(plan.sowing_date)
        if not (start <= md <= end):
            violations.append(f"sowing date {plan.sowing_date} is outside {start} to {end}")

    fertilizers = allowed.get("fertilizer") or []
    if fertilizers and float(plan.fertilizer_n_kg_ha) not in _float_allowed(fertilizers):
        violations.append(f"fertilizer {plan.fertilizer_n_kg_ha} is not in options.csv")

    return RuleCheckResult(passed=not violations, violations=violations)