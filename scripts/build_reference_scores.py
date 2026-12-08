"""Fixed and grid reference yields under evaluation soil (and experiment sensitivity)."""

import argparse
import json
import os
import sys

os.environ.setdefault("AGRISAGE_APSIM_WORKERS", "1")
from pathlib import Path

import pandas as pd

from agrisage_agents.provenance import hashes_match, run_provenance
from agrisage_agents.schemas import Plan
from agrisage_agents.scoring import attach_economics, economics_missing, score_locked_plan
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


def try_build_member_cache(year: int) -> bool:
    """Build p10 member cache when 25 SEAS5 member mets exist. Returns True if cache is present after."""
    try:
        member_weather_paths(year)
    except FileNotFoundError:
        print(f"No member weather for {year}; skipping member cache (fixed/grid use observed met).", file=sys.stderr)
        return member_cache_valid(year)
    if not member_cache_valid(year):
        print(f"Building member cache for {year}...")
        build_member_cache(year)
    return member_cache_valid(year)


def build_member_cache(year: int) -> None:
    paths = member_weather_paths(year)
    plan = fixed_plan(year)
    soil = active_scenario_name()
    result = simulator.run_plan(plan, [str(p) for p in paths], soil_scenario=soil)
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


def rebuild_reference_csvs(scores: Path) -> None:
    """Aggregate all on-disk fixed/grid JSON into CSVs (safe when --year scores a single year)."""
    fixed_dir = scores / "fixed"
    grid_dir = scores / "grid"
    def _load_json(path: Path) -> dict:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if economics_missing(payload):
            payload = attach_economics(payload)
            path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload

    fixed_paths = sorted(fixed_dir.glob("fixed*.json")) if fixed_dir.is_dir() else []
    fixed_rows = []
    for path in fixed_paths:
        if path.name.startswith("fixed_experiment_sensitivity_"):
            tag = "fixed_experiment_sensitivity"
        else:
            tag = "fixed"
        payload = _load_json(path)
        fixed_rows.append({**payload, "tag": tag})
    if fixed_rows:
        fixed_path = scores / "reference_fixed.csv"
        pd.DataFrame(fixed_rows).to_csv(fixed_path, index=False)
        print(f"Wrote {fixed_path} ({len(fixed_rows)} rows from disk)")
    grid_paths = sorted(grid_dir.glob("*.json")) if grid_dir.is_dir() else []
    if not grid_paths:
        return
    grid_rows = []
    for path in grid_paths:
        payload = _load_json(path)
        if "cell_id" not in payload:
            payload["cell_id"] = path.stem
        grid_rows.append({**payload, "tag": "grid"})
    frame = pd.DataFrame(grid_rows)
    grid_path = scores / "reference_grid.csv"
    frame.to_csv(grid_path, index=False)
    best = frame.loc[frame.groupby("year")["yield_kg_ha"].idxmax()]
    best_path = scores / "reference_best.csv"
    best.to_csv(best_path, index=False)
    print(f"Wrote {grid_path} ({len(grid_rows)} cells) and {best_path}")


def score_year_reference(year: int, *, skip_grid: bool) -> None:
    """Score fixed + grid from observed season met; member cache is optional."""
    met = ROOT / "data/processed/met" / f"katumani_{year}.met"
    if not met.is_file():
        print(f"Skip {year}: missing {met.name}", file=sys.stderr)
        return
    try_build_member_cache(year)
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
        print(f"Fixed {year} {tag} {row['yield_kg_ha']} kg/ha")
    if skip_grid:
        return
    for md in SOW_MD:
        for density in DENSITIES:
            for nitrogen in NITROGEN:
                cell_id = grid_cell_id(year, md, density, nitrogen)
                json_path = score_json_path(cell_id, fixed=False)
                if cell_json_valid(json_path, year):
                    continue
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
    print(f"Grid {year} done ({len(SOW_MD)*len(DENSITIES)*len(NITROGEN)} cells)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-grid", action="store_true", help="Only run fixed reference rows")
    parser.add_argument("--year", type=int, default=0, help="Single year only")
    args = parser.parse_args(argv)
    scores = ROOT / "outputs" / "scores"
    (scores / "fixed").mkdir(parents=True, exist_ok=True)
    (scores / "grid").mkdir(parents=True, exist_ok=True)
    years = [args.year] if args.year else EVAL_YEARS
    for year in years:
        if year == 2026:
            continue
        score_year_reference(year, skip_grid=args.skip_grid)
    rebuild_reference_csvs(scores)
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