"""Sweep soil candidates for evaluation. Requires APSIM configured."""

import json
import sys
from pathlib import Path

from agrisage_agents.schemas import Plan
from agrisage_agents.simulator import models_exe, run_plan, write_plan_file, yield_kg_ha
from agrisage_data.site import ROOT, apsimx_path

CANDIDATES = [
    ("R0", {"initial_residue_mass_kg_ha": 0}),
    ("F0", {"fom_scale": 0}),
    ("C50", {"carbon_scale": 0.5}),
    ("R0F0C50", {"initial_residue_mass_kg_ha": 0, "fom_scale": 0, "carbon_scale": 0.5}),
    (
        "R0F0C30N",
        {"initial_residue_mass_kg_ha": 0, "fom_scale": 0, "carbon_scale": 0.3, "no3_scale": 0.1, "nh4_scale": 0.1},
    ),
]

YEARS = [2017, 2019, 2022]


def main() -> int:
    try:
        models_exe()
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    rows = []
    work = ROOT / "outputs" / "apsim" / "soil_ladder"
    work.mkdir(parents=True, exist_ok=True)
    for tag, settings in CANDIDATES:
        for year in YEARS:
            for nitrogen in (0.0, 120.0):
                plan = Plan(
                    variety="Katumani",
                    sowing_date=f"{year}-10-15",
                    density_per_m2=4.22,
                    fertilizer_n_kg_ha=nitrogen,
                    rationale=f"ladder {tag}",
                )
                met = ROOT / "data" / "processed" / "met" / f"katumani_{year}.met"
                if not met.is_file():
                    print(f"Missing {met}", file=sys.stderr)
                    return 1
                dest = work / f"{tag}_y{year}_n{int(nitrogen)}.apsimx"
                write_plan_file(apsimx_path(), dest, plan, met, soil_override=settings)
                from agrisage_agents.simulator import models_exe as exe
                import subprocess

                completed = subprocess.run([str(models_exe()), str(dest)], cwd=str(work), capture_output=True, text=True)
                if completed.returncode != 0:
                    print(completed.stderr[-500:], file=sys.stderr)
                    return 1
                yld = yield_kg_ha(dest.with_suffix(".db"))
                rows.append({"tag": tag, "year": year, "n_kg_ha": nitrogen, "yield_kg_ha": round(yld, 1)})
                print(tag, year, nitrogen, yld)
    out = work / "ladder_results.json"
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())