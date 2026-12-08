"""Write docs/results_2026-12-08.md and figures from score files only."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from agrisage_data.site import ROOT

EVAL_YEARS = list(range(2017, 2026))
MODELS = ("gemini", "qwen")
DATE = "2026-12-08"


def oct_dec_rain(year: int) -> float | None:
    path = ROOT / "data" / "raw" / "chirps" / "gee" / f"chirps_{year}.csv"
    if not path.is_file():
        return None
    frame = pd.read_csv(path, parse_dates=["date"], index_col="date")
    return float(frame.loc[f"{year}-10-01":f"{year}-12-31", "rain"].sum())


def sow_fortnight(sowing_date: str) -> str:
    month_day = sowing_date[5:10]
    if month_day >= "10-15" and month_day <= "10-31":
        return "15-31 Oct"
    if month_day >= "11-01" and month_day <= "11-14":
        return "1-14 Nov"
    return "15-30 Nov"


def load_run_scores() -> list[dict]:
    rows = []
    for model in MODELS:
        for year in EVAL_YEARS:
            for repeat in (1, 2, 3):
                path = ROOT / "outputs" / "scores" / f"{year}_{model}_r{repeat}.json"
                if not path.is_file():
                    continue
                payload = json.loads(path.read_text(encoding="utf-8"))
                run_path = ROOT / "outputs" / "runs" / f"{year}_{model}_r{repeat}.json"
                outcome = payload.get("outcome", "locked")
                if run_path.is_file():
                    run = json.loads(run_path.read_text(encoding="utf-8"))
                    outcome = run.get("outcome", outcome)
                payload["model"] = model
                payload["repeat"] = repeat
                payload["outcome"] = outcome
                rows.append(payload)
    return rows


def main() -> int:
    scores = ROOT / "outputs" / "scores"
    fixed = pd.read_csv(scores / "reference_fixed.csv") if (scores / "reference_fixed.csv").is_file() else pd.DataFrame()
    best = pd.read_csv(scores / "reference_best.csv") if (scores / "reference_best.csv").is_file() else pd.DataFrame()
    grid_count = len(list((scores / "grid").glob("*.json"))) if (scores / "grid").is_dir() else 0
    run_rows = load_run_scores()
    summary: dict = {"years": {}, "models": {}, "fixed_pct_of_best": None, "plan_behaviour": {}}

    lines = [f"# Evaluation results — {DATE}\n"]
    lines.append("| Year | Oct–Dec rain (mm) | Fixed yield | Best yield |")
    lines.append("| ---: | ---: | ---: | ---: |")

    for year in EVAL_YEARS:
        rain = oct_dec_rain(year)
        f_y = fixed.loc[(fixed["year"] == year) & (fixed["tag"] == "fixed"), "yield_kg_ha"]
        b_y = best.loc[best["year"] == year, "yield_kg_ha"] if not best.empty and year in best["year"].values else []
        rain_v = round(rain, 2) if rain is not None else None
        fixed_v = round(float(f_y.iloc[0]), 2) if len(f_y) else None
        best_v = round(float(b_y.iloc[0]), 2) if len(b_y) else None
        lines.append(f"| {year} | {rain_v if rain_v is not None else 'missing'} | {fixed_v if fixed_v is not None else 'missing'} | {best_v if best_v is not None else 'missing'} |")
        summary["years"][str(year)] = {"rain_mm": rain_v, "fixed_yield": fixed_v, "best_yield": best_v, "grid_cells": grid_count}

    for model in MODELS:
        section = []
        model_summary = {"per_year": {}, "mean_pct_of_best": None}
        pct_list = []
        beat_fixed = 0
        diffs = []
        for year in EVAL_YEARS:
            year_scores = [r for r in run_rows if r["model"] == model and r["year"] == year]
            yields = [float(r["yield_kg_ha"]) for r in year_scores if "yield_kg_ha" in r]
            best_y = summary["years"].get(str(year), {}).get("best_yield")
            fixed_y = summary["years"].get(str(year), {}).get("fixed_yield")
            mean_y = float(np.mean(yields)) if yields else None
            pct = round(100 * mean_y / best_y, 2) if mean_y and best_y else None
            if pct is not None:
                pct_list.append(pct)
            if mean_y and fixed_y and mean_y > fixed_y:
                beat_fixed += 1
            if mean_y and fixed_y:
                diffs.append(mean_y - fixed_y)
            failed = sum(1 for r in year_scores if r.get("outcome") == "failed")
            p10_rej = sum(1 for r in year_scores if r.get("outcome") == "p10_rejected")
            rules_fail = sum(1 for r in year_scores if r.get("outcome") == "rules_failed")
            model_summary["per_year"][str(year)] = {
                "mean_yield": round(mean_y, 2) if mean_y else None,
                "min_yield": round(min(yields), 2) if yields else None,
                "max_yield": round(max(yields), 2) if yields else None,
                "pct_of_best": pct,
                "valid_repeats": len(yields),
                "p10_rejected": p10_rej,
                "rules_failed": rules_fail,
                "failed": failed,
            }
        model_summary["mean_pct_of_best"] = round(float(np.mean(pct_list)), 2) if pct_list else None
        model_summary["years_beating_fixed"] = beat_fixed
        if diffs:
            model_summary["paired_diff_vs_fixed_kg_ha"] = {
                "mean": round(float(np.mean(diffs)), 2),
                "min": round(float(min(diffs)), 2),
                "max": round(float(max(diffs)), 2),
            }
        summary["models"][model] = model_summary
        lines.append(f"\n### {model}\n")
        lines.append("| Year | Mean yield | Min–max | % of best | Valid | p10_rej | rules_fail | failed |")
        lines.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for year in EVAL_YEARS:
            py = model_summary["per_year"].get(str(year), {})
            lines.append(
                f"| {year} | {py.get('mean_yield', '—')} | "
                f"{py.get('min_yield', '—')}–{py.get('max_yield', '—')} | "
                f"{py.get('pct_of_best', '—')} | {py.get('valid_repeats', 0)} | "
                f"{py.get('p10_rejected', 0)} | {py.get('rules_failed', 0)} | {py.get('failed', 0)} |"
            )

    if not best.empty and not fixed.empty:
        fixed_pcts = []
        for year in EVAL_YEARS:
            fy = summary["years"][str(year)].get("fixed_yield")
            by = summary["years"][str(year)].get("best_yield")
            if fy and by:
                fixed_pcts.append(100 * fy / by)
        summary["fixed_pct_of_best"] = round(float(np.mean(fixed_pcts)), 2) if fixed_pcts else None
        lines.append(f"\n## Overall (descriptive)\n\nFixed plan mean % of best: **{summary['fixed_pct_of_best']}**.\n")
        for model in MODELS:
            ms = summary["models"][model]
            lines.append(
                f"- **{model}:** mean % of best {ms.get('mean_pct_of_best')}; "
                f"beat fixed in {ms.get('years_beating_fixed', 0)} years."
            )
            pdiff = ms.get("paired_diff_vs_fixed_kg_ha")
            if pdiff:
                lines.append(
                    f"  Paired mean difference vs fixed: {pdiff['mean']} kg/ha "
                    f"(range {pdiff['min']} to {pdiff['max']}).\n"
                )

    fort = Counter()
    dens = Counter()
    n_counter = Counter()
    agreement = Counter()
    for model in MODELS:
        for year in EVAL_YEARS:
            plans = []
            for repeat in (1, 2, 3):
                run_path = ROOT / "outputs" / "runs" / f"{year}_{model}_r{repeat}.json"
                if run_path.is_file():
                    run = json.loads(run_path.read_text(encoding="utf-8"))
                    p = run["plan"]
                    plans.append((p["sowing_date"], p["density_per_m2"], p["fertilizer_n_kg_ha"]))
                    fort[sow_fortnight(p["sowing_date"])] += 1
                    dens[p["density_per_m2"]] += 1
                    n_counter[p["fertilizer_n_kg_ha"]] += 1
            if len(plans) == 3 and len(set(plans)) == 1:
                agreement[(model, year)] = 1
    summary["plan_behaviour"] = {
        "fortnight": dict(fort),
        "density": {str(k): v for k, v in dens.items()},
        "nitrogen": {str(k): v for k, v in n_counter.items()},
        "full_repeat_agreement": len(agreement),
    }
    lines.append("\n## Plan behaviour\n")
    lines.append(f"Fortnight counts: {dict(fort)}.\n")
    lines.append(f"Density counts: {dict(dens)}.\n")
    lines.append(f"Nitrogen counts: {dict(n_counter)}.\n")
    lines.append(f"Years with 3 identical repeats (per model): {len(agreement)}.\n")

    lines.append("\n## Soil sensitivity\n")
    if not fixed.empty:
        for year in EVAL_YEARS:
            ev = fixed.loc[(fixed["year"] == year) & (fixed["tag"] == "fixed"), "yield_kg_ha"]
            ex = fixed.loc[(fixed["year"] == year) & (fixed["tag"] == "fixed_experiment_sensitivity"), "yield_kg_ha"]
            if len(ev) and len(ex):
                lines.append(f"- {year}: evaluation {float(ev.iloc[0]):.2f} vs experiment {float(ex.iloc[0]):.2f} kg/ha\n")

    lines.append(
        "\n## Limitations\n\n"
        "Evaluation soil fertility is assumed, not calibrated to field yields. "
        "Scores use APSIM yield rather than field trials, a single cultivar, and a leave-one-out bias "
        "set of at most eight years. Temperature offsets come from 1986–1988 only. "
        "Claude was not run.\n"
    )

    fig_dir = ROOT / "outputs" / "results"
    fig_dir.mkdir(parents=True, exist_ok=True)
    if not fixed.empty and not best.empty:
        fig, ax = plt.subplots(figsize=(10, 5))
        years = EVAL_YEARS
        fx = [summary["years"][str(y)]["fixed_yield"] for y in years if summary["years"][str(y)].get("fixed_yield")]
        bx = [summary["years"][str(y)]["best_yield"] for y in years if summary["years"][str(y)].get("best_yield")]
        ax.plot(years[: len(fx)], fx, label="fixed", marker="o")
        ax.plot(years[: len(bx)], bx, label="best grid", marker="s")
        for model in MODELS:
            ys = [summary["models"][model]["per_year"].get(str(y), {}).get("mean_yield") for y in years]
            mins = [summary["models"][model]["per_year"].get(str(y), {}).get("min_yield") for y in years]
            maxs = [summary["models"][model]["per_year"].get(str(y), {}).get("max_yield") for y in years]
            valid_y = [y for y, v in zip(years, ys) if v is not None]
            valid_m = [v for v in ys if v is not None]
            if valid_m:
                ax.plot(valid_y, valid_m, label=f"{model} mean", marker="^")
                for x, lo, hi in zip(valid_y, mins, maxs):
                    if lo is not None and hi is not None:
                        ax.vlines(x, lo, hi, colors="gray", alpha=0.4)
        ax.set_ylabel("Yield (kg/ha)")
        ax.set_xlabel("Sowing year")
        ax.legend()
        fig.tight_layout()
        fig.savefig(fig_dir / "yield_by_year.png", dpi=120)
        plt.close(fig)

        fig2, ax2 = plt.subplots(figsize=(8, 5))
        for model in MODELS:
            pcts = [
                summary["models"][model]["per_year"].get(str(y), {}).get("pct_of_best")
                for y in EVAL_YEARS
            ]
            valid = [(y, p) for y, p in zip(EVAL_YEARS, pcts) if p is not None]
            if valid:
                ax2.plot([a for a, _ in valid], [b for _, b in valid], marker="o", label=model)
        ax2.set_ylabel("% of best grid yield")
        ax2.set_xlabel("Sowing year")
        ax2.legend()
        fig2.tight_layout()
        fig2.savefig(fig_dir / "pct_of_best.png", dpi=120)
        plt.close(fig2)

    out_md = ROOT / "docs" / f"results_{DATE}.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary_path = fig_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_md} and {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())