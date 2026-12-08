"""Write docs/results_2026-12-08.md and yield_by_year.png from score files."""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from agrisage_data.site import ROOT

EVAL_YEARS = list(range(2017, 2026))


def oct_dec_rain(year: int) -> float | None:
    path = ROOT / "data" / "raw" / "chirps" / "gee" / f"chirps_{year}.csv"
    if not path.is_file():
        return None
    frame = pd.read_csv(path, parse_dates=["date"], index_col="date")
    window = frame.loc[f"{year}-10-01":f"{year}-12-31", "rain"]
    return float(window.sum())


def main() -> int:
    scores = ROOT / "outputs" / "scores"
    runs = ROOT / "outputs" / "runs"
    fixed = pd.read_csv(scores / "reference_fixed.csv") if (scores / "reference_fixed.csv").is_file() else pd.DataFrame()
    best = pd.read_csv(scores / "reference_best.csv") if (scores / "reference_best.csv").is_file() else pd.DataFrame()
    run_scores = sorted(scores.glob("201*_*.json")) + sorted(scores.glob("202*_*.json"))
    model_rows = []
    for path in run_scores:
        if path.name.startswith("reference"):
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        model_rows.append(payload)
    out_md = ROOT / "docs" / "results_2026-12-08.md"
    lines = ["# Evaluation results — 8 December 2026\n", "| Year | Oct–Dec rain (mm) | Fixed yield | Best yield |", "| ---: | ---: | ---: | ---: |"]
    for year in EVAL_YEARS:
        rain = oct_dec_rain(year)
        f_y = fixed.loc[(fixed["year"] == year) & (fixed["tag"] == "fixed"), "yield_kg_ha"]
        b_y = best.loc[best["year"] == year, "yield_kg_ha"] if not best.empty else []
        lines.append(
            f"| {year} | {rain if rain is not None else 'missing'} | "
            f"{float(f_y.iloc[0]) if len(f_y) else 'missing'} | "
            f"{float(b_y.iloc[0]) if len(b_y) else 'missing'} |"
        )
    lines.append("\n## Model runs\n")
    if not model_rows:
        lines.append("No scored agent runs yet. Run `scripts/run_evaluation_batch.py`.\n")
    else:
        lines.append(f"{len(model_rows)} score files under `outputs/scores/`.\n")
    lines.append("\n## Traceability\n\nNumbers from `outputs/scores/reference_*.csv` and `outputs/scores/<run_id>.json`.\n")
    out_md.write_text("\n".join(lines), encoding="utf-8")
    fig_dir = ROOT / "outputs" / "results"
    fig_dir.mkdir(parents=True, exist_ok=True)
    if not fixed.empty and not best.empty:
        fig, ax = plt.subplots(figsize=(10, 5))
        years = EVAL_YEARS
        fx = [float(fixed.loc[(fixed["year"] == y) & (fixed["tag"] == "fixed"), "yield_kg_ha"].iloc[0]) for y in years if len(fixed.loc[(fixed["year"] == y) & (fixed["tag"] == "fixed")])]
        bx = [float(best.loc[best["year"] == y, "yield_kg_ha"].iloc[0]) for y in years if y in best["year"].values]
        ax.plot(years[: len(fx)], fx, label="fixed", marker="o")
        ax.plot(years[: len(bx)], bx, label="best grid", marker="s")
        ax.set_ylabel("Yield (kg/ha)")
        ax.set_xlabel("Sowing year")
        ax.legend()
        fig.tight_layout()
        fig.savefig(fig_dir / "yield_by_year.png", dpi=120)
        plt.close(fig)
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())