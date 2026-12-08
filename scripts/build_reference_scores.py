"""Fixed and grid reference yields under evaluation soil (and experiment sensitivity)."""

import argparse
import sys
from pathlib import Path

import pandas as pd

from agrisage_agents.schemas import Plan
from agrisage_agents.scoring import score_locked_plan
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-grid", action="store_true", help="Only run fixed reference rows")
    args = parser.parse_args(argv)
    scores = ROOT / "outputs" / "scores"
    scores.mkdir(parents=True, exist_ok=True)
    fixed_rows = []
    grid_rows = []
    for year in EVAL_YEARS:
        met = ROOT / "data/processed/met" / f"katumani_{year}.met"
        if not met.is_file():
            print(f"Skip {year}: missing {met.name}", file=sys.stderr)
            continue
        plan = fixed_plan(year)
        try:
            result = score_locked_plan(plan, year, soil_scenario="evaluation")
            fixed_rows.append({**result, "tag": "fixed", "soil_scenario": "evaluation"})
            sens = score_locked_plan(plan, year, soil_scenario="experiment")
            fixed_rows.append({**sens, "tag": "fixed_experiment_sensitivity", "soil_scenario": "experiment"})
        except Exception as exc:
            print(f"Fixed {year} failed: {exc}", file=sys.stderr)
            return 1
        print(f"Fixed {year} eval {result['yield_kg_ha']} kg/ha")
        if args.skip_grid:
            continue
        for md in SOW_MD:
            for density in DENSITIES:
                for nitrogen in NITROGEN:
                    p = Plan(
                        variety="Katumani",
                        sowing_date=f"{year}-{md}",
                        density_per_m2=density,
                        fertilizer_n_kg_ha=float(nitrogen),
                        rationale="grid",
                    )
                    try:
                        row = score_locked_plan(p, year, soil_scenario="evaluation")
                    except Exception as exc:
                        print(f"Grid {year} {md} {density} N{nitrogen} failed: {exc}", file=sys.stderr)
                        return 1
                    grid_rows.append({**row, "tag": "grid"})
        print(f"Grid {year} done ({len(SOW_MD)*len(DENSITIES)*len(NITROGEN)} runs)")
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
        for year in sorted(frame["year"].unique()):
            f_y = [r["yield_kg_ha"] for r in fixed_rows if r["year"] == year and r["tag"] == "fixed"]
            b_y = float(best.loc[best["year"] == year, "yield_kg_ha"].iloc[0])
            if f_y and b_y < f_y[0]:
                print(f"WARNING: year {year} best {b_y} < fixed {f_y[0]}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())