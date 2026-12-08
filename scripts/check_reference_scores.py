"""Validate reference grid outputs. Writes outputs/checks/reference_checks.md."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from agrisage_agents.schemas import Plan
from agrisage_agents.scoring import score_locked_plan
from agrisage_agents.soil_scenario import active_scenario_name
from agrisage_data.site import ROOT

EVAL_YEARS = list(range(2017, 2026))
SOW_MD = ["10-15", "11-01", "11-15", "11-30"]
DENSITIES = [1.1, 2.18, 4.22]
NITROGEN = [0, 120]
CELLS_PER_YEAR = len(SOW_MD) * len(DENSITIES) * len(NITROGEN)
RNG = random.Random(20261208)


def year_inputs_pending(year: int) -> bool:
    met = ROOT / "data" / "processed" / "met" / f"katumani_{year}.met"
    chirps = ROOT / "data" / "raw" / "chirps" / "gee" / f"chirps_{year}.csv"
    return not met.is_file() or not chirps.is_file()


def oct_dec_rain(year: int) -> float:
    path = ROOT / "data" / "raw" / "chirps" / "gee" / f"chirps_{year}.csv"
    frame = pd.read_csv(path, parse_dates=["date"], index_col="date")
    return float(frame.loc[f"{year}-10-01":f"{year}-12-31", "rain"].sum())


def main() -> int:
    scores = ROOT / "outputs" / "scores"
    grid_dir = scores / "grid"
    fixed_dir = scores / "fixed"
    lines = ["# Reference score checks\n"]
    failures: list[str] = []

    pending_years = [y for y in EVAL_YEARS if year_inputs_pending(y)]
    ready_years = [y for y in EVAL_YEARS if y not in pending_years and y != 2026]
    expected_cells = CELLS_PER_YEAR * len(ready_years)
    grid_files = sorted(grid_dir.glob("*.json")) if grid_dir.is_dir() else []
    if pending_years:
        lines.append(f"## Pending years (inputs downloading)\n\n{', '.join(str(y) for y in pending_years)}\n\n")
    if len(grid_files) != expected_cells:
        failures.append(f"Expected {expected_cells} grid JSON files ({len(ready_years)} ready years), found {len(grid_files)}")
    grid_rows = []
    for path in grid_files:
        grid_rows.append(json.loads(path.read_text(encoding="utf-8")))
    frame = pd.DataFrame(grid_rows) if grid_rows else pd.DataFrame()

    fixed_rows = []
    for year in ready_years:
        path = fixed_dir / f"fixed_{year}.json"
        if not path.is_file():
            failures.append(f"Missing {path.name}")
            continue
        fixed_rows.append(json.loads(path.read_text(encoding="utf-8")))

    if not frame.empty:
        for year in ready_years:
            year_cells = frame[frame["year"] == year]
            if len(year_cells) != CELLS_PER_YEAR:
                failures.append(f"{year}: expected {CELLS_PER_YEAR} grid cells, found {len(year_cells)}")
                continue
            f_path = fixed_dir / f"fixed_{year}.json"
            if f_path.is_file():
                fixed_y = float(json.loads(f_path.read_text(encoding="utf-8"))["yield_kg_ha"])
                best_y = float(year_cells["yield_kg_ha"].max())
                if best_y < fixed_y - 0.01:
                    failures.append(f"{year}: best {best_y} < fixed {fixed_y}")
                fixed_cell = grid_cell_match(year, fixed_y, year_cells)
                if fixed_cell is None:
                    failures.append(f"{year}: no grid cell matches fixed yield {fixed_y}")
        expected_low_density = []
        failures_n = []
        total_pairs = 0
        for year in ready_years:
            sub = frame[frame["year"] == year]
            for md in SOW_MD:
                for density in DENSITIES:
                    suffix = f"-{md}"
                    pair0 = sub[
                        (sub["plan"].apply(lambda p, s=suffix: str(p["sowing_date"]).endswith(s)))
                        & (sub["plan"].apply(lambda p, d=density: abs(float(p["density_per_m2"]) - d) < 0.01))
                        & (sub["plan"].apply(lambda p: float(p["fertilizer_n_kg_ha"]) == 0))
                    ]
                    pair120 = sub[
                        (sub["plan"].apply(lambda p, s=suffix: str(p["sowing_date"]).endswith(s)))
                        & (sub["plan"].apply(lambda p, d=density: abs(float(p["density_per_m2"]) - d) < 0.01))
                        & (sub["plan"].apply(lambda p: float(p["fertilizer_n_kg_ha"]) == 120))
                    ]
                    if pair0.empty or pair120.empty:
                        continue
                    total_pairs += 1
                    y0 = float(pair0.iloc[0]["yield_kg_ha"])
                    y120 = float(pair120.iloc[0]["yield_kg_ha"])
                    if y120 <= y0:
                        label = f"{year} {md} d{density}: N120 {y120:.2f} <= N0 {y0:.2f}"
                        if abs(density - 1.1) < 0.01:
                            expected_low_density.append(label)
                        elif abs(density - 2.18) < 0.01 or abs(density - 4.22) < 0.01:
                            if y120 < 0.99 * y0:
                                failures_n.append(label)
        lines.append(
            f"## N120 vs N0\n\nExpected at 1.1 plants/m² (APSIM): **{len(expected_low_density)}** cells.\n"
        )
        for item in expected_low_density[:50]:
            lines.append(f"- {item}\n")
        lines.append(f"\nFailures (>1% below N0 at 2.18 or 4.22): **{len(failures_n)}**\n")
        for item in failures_n:
            lines.append(f"- FAIL: {item}\n")
            failures.append(item)
        lines.append(f"- Compared {total_pairs} date/density pairs.\n")

        rains = []
        yields_f = []
        for year in ready_years:
            f_path = fixed_dir / f"fixed_{year}.json"
            if f_path.is_file():
                rains.append(oct_dec_rain(year))
                yields_f.append(float(json.loads(f_path.read_text(encoding="utf-8"))["yield_kg_ha"]))
        if len(rains) >= 3:
            corr = float(np.corrcoef(rains, yields_f)[0, 1])
            lines.append(f"\n## Fixed yield vs Oct–Dec rain\n\ncorrelation = {corr:.4f}\n\n")
            lines.append("| Year | rain (mm) | fixed yield |\n| ---: | ---: | ---: |\n")
            for year, rain, yld in zip(ready_years[: len(rains)], rains, yields_f):
                lines.append(f"| {year} | {rain:.2f} | {yld:.2f} |\n")
        if not frame.empty:
            lines.append(
                f"\n## Best yield range\n\nmin {frame.groupby('year')['yield_kg_ha'].max().min():.2f}, "
                f"max {frame.groupby('year')['yield_kg_ha'].max().max():.2f} kg/ha\n"
            )

    if grid_files:
        sample = RNG.sample(grid_files, min(3, len(grid_files)))
        lines.append("\n## Re-score sample cells\n\n")
        for path in sample:
            stored = json.loads(path.read_text(encoding="utf-8"))
            plan = Plan.model_validate(stored["plan"])
            fresh = score_locked_plan(plan, int(stored["year"]), soil_scenario=active_scenario_name())
            ok = abs(fresh["yield_kg_ha"] - float(stored["yield_kg_ha"])) < 0.01
            lines.append(f"- {path.name}: {'match' if ok else 'MISMATCH'} ({stored['yield_kg_ha']} vs {fresh['yield_kg_ha']})\n")
            if not ok:
                failures.append(f"Re-score mismatch {path.name}")

    status = "PASS" if not failures else "FAIL"
    lines.insert(1, f"Overall: **{status}**\n\n")
    for item in failures:
        lines.append(f"- FAIL: {item}\n")
    out = ROOT / "outputs" / "checks" / "reference_checks.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(lines), encoding="utf-8")
    print(f"Wrote {out} — {status}")
    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    return 0


def grid_cell_match(year: int, fixed_y: float, year_cells: pd.DataFrame):
    hits = year_cells[abs(year_cells["yield_kg_ha"] - fixed_y) < 0.01]
    if hits.empty:
        return None
    return hits.iloc[0]


if __name__ == "__main__":
    sys.exit(main())