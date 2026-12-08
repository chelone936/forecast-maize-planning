"""Fixed and grid reference yields under evaluation soil (and experiment sensitivity)."""

import argparse
import json
import os
import sys

os.environ.setdefault("AGRISAGE_APSIM_WORKERS", "1")
from pathlib import Path

import pandas as pd

from agrisage_agents.provenance import hashes_match
from agrisage_agents.schemas import Plan
from agrisage_agents.scoring import score_locked_plan
from agrisage_agents.p10_check import member_weather_paths, cache_path as member_cache_path
from agrisage_agents import simulator
from agrisage_agents.soil_scenario import active_scenario_name
from agrisage_data.site import ROOT

EVAL_YEARS = list(range(2017, 2026))
SOW_MD = ["10-15", "11-01", "11-15", "11-30"]
DENSITIES = [1.1, 2.18, 4.22]
NITROGEN = [0, 120]


def fixed_plan(year: int) -> Plan:
    return Plan(
        variety="Katumani",
        sowing_date=f"{year}-10-15",
        density_per_m2=4.22,
        fertilizer_n_kg_ha=0,
        rationale="fixed reference",
    )


def grid_cell_id(year: int, md: str, density: float, nitrogen: int) -> str:
    dens = str(density).replace(".", "p")
    return f"{year}_{md}_d{dens}_n{nitrogen}"


def score_json_path(cell_id: str, *, fixed: bool = False) -> Path:
    folder = ROOT / "outputs" / "scores" / ("fixed" if fixed else "grid")
    return folder / f"{cell_id}.json"


def member_cache_valid(year: int) -> bool:
    path = member_cache_path(year)
    if not path.is_file():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    yields = [float(v) for v in payload.get("yields_kg_ha") or []]
    if len(yields) != 25 or any(v <= 0 for v in yields):
        return False
    return hashes_match(payload.get("input_hashes") or {}, year)


def cell_json_valid(path: Path, year: int) -> bool:
    if not path.is_file():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    required = ("yield_kg_ha", "soil_scenario", "apsim_version", "git_commit", "input_hashes")
    if not all(key in payload for key in required):
        return False
    return hashes_match(payload.get("input_hashes") or {}, year)


def build_member_cache(year: int) -> None:
    paths = member_weather_paths(year)
    plan = fixed_plan(year)
    soil = active_scenario_name()
    result = simulator.run_plan(plan, [str(p) for p in paths], soil_scenario=soil)
    from agrisage_agents.provenance import run_provenance

    prov = run_provenance(year)
    payload = {
        "year": year,
        "yields_kg_ha": result.per_member_yields_kg_ha,
        "p10": result.p10,
        "soil_scenario": soil,
        "apsim_version": prov["apsim_version"],
        "git_commit": prov["git_commit"],
        "input_hashes": prov["input_hashes"],
    }
    member_cache_path(year).parent.mkdir(parents=True, exist_ok=True)
    member_cache_path(year).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-grid", action="store_true", help="Only run fixed reference rows")
    parser.add_argument("--year", type=int, default=0, help="Single year only")
    args = parser.parse_args(argv)
    scores = ROOT / "outputs" / "scores"
    (scores / "fixed").mkdir(parents=True, exist_ok=True)
    (scores / "grid").mkdir(parents=True, exist_ok=True)
    years = [args.year] if args.year else EVAL_YEARS
    fixed_rows = []
    grid_rows = []
    for year in years:
        if year == 2026:
            continue
        met = ROOT / "data/processed/met" / f"katumani_{year}.met"
        if not met.is_file():
            print(f"Skip {year}: missing {met.name}", file=sys.stderr)
            continue
        try:
            member_weather_paths(year)
            if not member_cache_valid(year):
                print(f"Building member cache for {year}...")
                build_member_cache(year)
        except FileNotFoundError:
            print(f"Skip {year}: member weather missing", file=sys.stderr)
            continue
        plan = fixed_plan(year)
        fixed_ids = [
            ("fixed", active_scenario_name()),
            ("fixed_experiment_sensitivity", "experiment"),
        ]
        for tag, soil in fixed_ids:
            cell_id = f"{tag}_{year}"
            json_path = score_json_path(cell_id, fixed=True)
            if cell_json_valid(json_path, year):
                row = json.loads(json_path.read_text(encoding="utf-8"))
            else:
                row = score_locked_plan(plan, year, soil_scenario=soil)
                row["tag"] = tag
                json_path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
            fixed_rows.append({**row, "tag": tag})
            print(f"Fixed {year} {tag} {row['yield_kg_ha']} kg/ha")
        if args.skip_grid:
            continue
        for md in SOW_MD:
            for density in DENSITIES:
                for nitrogen in NITROGEN:
                    cell_id = grid_cell_id(year, md, density, nitrogen)
                    json_path = score_json_path(cell_id, fixed=False)
                    if cell_json_valid(json_path, year):
                        row = json.loads(json_path.read_text(encoding="utf-8"))
                    else:
                        p = Plan(
                            variety="Katumani",
                            sowing_date=f"{year}-{md}",
                            density_per_m2=density,
                            fertilizer_n_kg_ha=float(nitrogen),
                            rationale="grid",
                        )
                        row = score_locked_plan(p, year, soil_scenario=active_scenario_name())
                        row["tag"] = "grid"
                        row["cell_id"] = cell_id
                        json_path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
                        print(f"Grid {cell_id} -> {row['yield_kg_ha']}")
                    grid_rows.append({**row, "tag": "grid", "cell_id": cell_id})
        print(f"Grid {year} done ({len(SOW_MD)*len(DENSITIES)*len(NITROGEN)} cells)")
    if fixed_rows:
        fixed_path = scores / "reference_fixed.csv"
        pd.DataFrame(fixed_rows).to_csv(fixed_path, index=False)
        print(f"Wrote {fixed_path}")
    if grid_rows:
        grid_path = scores / "reference_grid.csv"
        frame = pd.DataFrame(grid_rows)
        frame.to_csv(grid_path, index=False)
        best = frame.loc[frame.groupby("year")["yield_kg_ha"].idxmax()]
        best_path = scores / "reference_best.csv"
        best.to_csv(best_path, index=False)
        print(f"Wrote {grid_path} and {best_path}")
    member_year = 2026
    try:
        member_weather_paths(member_year)
        if not member_cache_valid(member_year):
            print(f"Building member cache for {member_year} (p10 only, not scored)...")
            build_member_cache(member_year)
    except FileNotFoundError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())