"""Write docs/results_2026-12-08.md and figures from score files only."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from agrisage_agents.economics import net_return_all_scenarios
from agrisage_agents.scoring import attach_economics, economics_missing
from agrisage_data.site import ROOT

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_evaluation_batch import discover_scored_models

EVAL_YEARS = list(range(2017, 2026))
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


def load_run_scores(models: list[str]) -> list[dict]:
    rows = []
    for model in models:
        for year in EVAL_YEARS:
            for repeat in (1, 2, 3):
                path = ROOT / "outputs" / "scores" / f"{year}_{model}_r{repeat}.json"
                if not path.is_file():
                    continue
                payload = json.loads(path.read_text(encoding="utf-8"))
                if economics_missing(payload):
                    payload = attach_economics(payload)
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


def plan_row(fixed: pd.DataFrame, year: int, plan_type: str, field: str):
    if fixed.empty or field not in fixed.columns:
        return None
    if "plan_type" in fixed.columns:
        sub = fixed[(fixed["year"] == year) & (fixed["plan_type"] == plan_type)]
    elif plan_type == "fixed" and "tag" in fixed.columns:
        sub = fixed[(fixed["year"] == year) & (fixed["tag"] == "fixed")]
    else:
        return None
    if sub.empty:
        return None
    val = sub.iloc[0][field]
    try:
        return round(float(val), 2)
    except (TypeError, ValueError):
        return None


def grid_analysis_excerpt() -> str:
    path = ROOT / "outputs" / "checks" / "grid_analysis.md"
    if not path.is_file():
        return "Grid analysis not run yet (`scripts/analyse_grid.py`).\n"
    text = path.read_text(encoding="utf-8")
    chunks = []
    for heading in (
        "## Best cell per year — Yield",
        "## Best cell per year — Net return — primary",
        "Mean % of best (LOO static)",
    ):
        if heading in text:
            start = text.index(heading)
            chunk = text[start : start + 1200]
            chunks.append(chunk.split("\n\n")[0:3])
    lines = ["\n## Grid analysis (summary)\n\n"]
    if "same in most years" in text:
        for line in text.splitlines():
            if "same in most years" in line or "Mean % of best (LOO static)" in line:
                lines.append(line + "\n")
    lines.append(f"\nFull report: `{path.relative_to(ROOT)}`.\n")
    return "".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--interim", action="store_true")
    args = parser.parse_args()
    scores = ROOT / "outputs" / "scores"
    fixed = pd.read_csv(scores / "reference_fixed.csv") if (scores / "reference_fixed.csv").is_file() else pd.DataFrame()
    best = pd.read_csv(scores / "reference_best.csv") if (scores / "reference_best.csv").is_file() else pd.DataFrame()
    grid_count = len(list((scores / "grid").glob("*.json"))) if (scores / "grid").is_dir() else 0
    models = discover_scored_models(scores)
    run_rows = load_run_scores(models)
    scored_runs = len(run_rows)
    summary: dict = {
        "interim": args.interim,
        "scored_agent_runs": scored_runs,
        "years": {},
        "models": {},
        "reference_plans": {},
        "fixed_pct_of_best": None,
        "plan_behaviour": {},
        "outcomes": {},
    }

    title = f"# Evaluation results — {DATE}\n"
    if args.interim:
        title = "Interim\n\n" + title
    lines = [title]
    lines.append(
        f"Agent score files on disk: **{scored_runs}** (models: {', '.join(models) if models else 'none'}).\n"
    )
    lines.append(
        "| Year | Rain | Fixed N0 | fixed_n120 | LOO yield | LOO net | Best grid | "
        "Gemini yield | Gemini net (primary) | % best (yield) | % best (net) |"
    )
    lines.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")

    for year in EVAL_YEARS:
        rain = oct_dec_rain(year)
        rain_v = round(rain, 2) if rain is not None else None
        fixed_v = plan_row(fixed, year, "fixed", "yield_kg_ha")
        fn120 = plan_row(fixed, year, "fixed_n120", "yield_kg_ha")
        loo_y = plan_row(fixed, year, "best_static_loo_yield", "yield_kg_ha")
        loo_n = plan_row(fixed, year, "best_static_loo_net", "net_return_primary")
        b_y = best.loc[best["year"] == year, "yield_kg_ha"] if not best.empty and year in best["year"].values else []
        best_v = round(float(b_y.iloc[0]), 2) if len(b_y) else None
        gemini_scores = [r for r in run_rows if r["model"] == "gemini" and r["year"] == year]
        g_y = round(float(np.mean([r["yield_kg_ha"] for r in gemini_scores])), 2) if gemini_scores else None
        g_net = (
            round(float(np.mean([r.get("net_return_primary") for r in gemini_scores if r.get("net_return_primary") is not None])), 2)
            if gemini_scores and all(r.get("net_return_primary") is not None for r in gemini_scores)
            else None
        )
        if g_net is None and g_y is not None:
            g_net = net_return_all_scenarios(g_y, float(gemini_scores[0]["plan"]["fertilizer_n_kg_ha"]))["primary"]
        pct_y = round(100 * g_y / best_v, 2) if g_y and best_v else None
        best_net = None
        if not best.empty and "net_return_primary" in best.columns and year in best["year"].values:
            best_net = round(float(best.loc[best["year"] == year, "net_return_primary"].iloc[0]), 2)
        pct_n = round(100 * g_net / best_net, 2) if g_net and best_net else None
        def cell(v):
            return v if v is not None else "—"

        lines.append(
            f"| {year} | {cell(rain_v)} | {cell(fixed_v)} | {cell(fn120)} | {cell(loo_y)} | {cell(loo_n)} | "
            f"{cell(best_v)} | {cell(g_y)} | {cell(g_net)} | {cell(pct_y)} | {cell(pct_n)} |"
        )
        summary["years"][str(year)] = {
            "rain_mm": rain_v,
            "fixed_yield": fixed_v,
            "fixed_n120_yield": fn120,
            "loo_yield": loo_y,
            "loo_net_primary": loo_n,
            "best_yield": best_v,
            "best_net_primary": best_net,
            "gemini_mean_yield": g_y,
            "gemini_mean_net_primary": g_net,
            "gemini_pct_of_best_yield": pct_y,
            "gemini_pct_of_best_net": pct_n,
            "grid_cells": grid_count,
        }

    outcomes = Counter(r.get("outcome", "locked") for r in run_rows)
    summary["outcomes"] = dict(outcomes)
    lines.append("\n## Planning outcomes (scored runs)\n")
    for key in ("locked", "p10_rejected", "rules_failed", "failed"):
        lines.append(f"- **{key}:** {outcomes.get(key, 0)}\n")

    for model in models:
        model_summary = {"per_year": {}, "mean_pct_of_best": None, "mean_pct_of_best_net": None}
        pct_list = []
        pct_net_list = []
        beat_fixed = 0
        for year in EVAL_YEARS:
            year_scores = [r for r in run_rows if r["model"] == model and r["year"] == year]
            yields = [float(r["yield_kg_ha"]) for r in year_scores if "yield_kg_ha" in r]
            mean_y = float(np.mean(yields)) if yields else None
            best_y = summary["years"][str(year)].get("best_yield")
            fixed_y = summary["years"][str(year)].get("fixed_yield")
            pct = round(100 * mean_y / best_y, 2) if mean_y and best_y else None
            nets = [float(r.get("net_return_primary")) for r in year_scores if r.get("net_return_primary") is not None]
            mean_net = float(np.mean(nets)) if nets else None
            best_net = summary["years"][str(year)].get("best_net_primary")
            pct_n = round(100 * mean_net / best_net, 2) if mean_net and best_net else None
            if pct is not None:
                pct_list.append(pct)
            if pct_n is not None:
                pct_net_list.append(pct_n)
            if mean_y and fixed_y and mean_y > fixed_y:
                beat_fixed += 1
            failed = sum(1 for r in year_scores if r.get("outcome") == "failed")
            locked = sum(1 for r in year_scores if r.get("outcome") == "locked")
            p10_rej = sum(1 for r in year_scores if r.get("outcome") == "p10_rejected")
            rules_fail = sum(1 for r in year_scores if r.get("outcome") == "rules_failed")
            model_summary["per_year"][str(year)] = {
                "mean_yield": round(mean_y, 2) if mean_y else None,
                "mean_net_primary": round(mean_net, 2) if mean_net else None,
                "pct_of_best": pct,
                "pct_of_best_net": pct_n,
                "valid_repeats": len(yields),
                "locked": locked,
                "p10_rejected": p10_rej,
                "rules_failed": rules_fail,
                "failed": failed,
            }
        model_summary["mean_pct_of_best"] = round(float(np.mean(pct_list)), 2) if pct_list else None
        model_summary["mean_pct_of_best_net"] = round(float(np.mean(pct_net_list)), 2) if pct_net_list else None
        model_summary["years_beating_fixed"] = beat_fixed
        summary["models"][model] = model_summary
        lines.append(f"\n### {model}\n")
        lines.append("| Year | Mean yield | Net (primary) | % best yield | % best net | repeats | locked | p10 | rules | fail |")
        lines.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for year in EVAL_YEARS:
            py = model_summary["per_year"].get(str(year), {})
            lines.append(
                f"| {year} | {py.get('mean_yield', '—')} | {py.get('mean_net_primary', '—')} | "
                f"{py.get('pct_of_best', '—')} | {py.get('pct_of_best_net', '—')} | {py.get('valid_repeats', 0)} | "
                f"{py.get('locked', 0)} | {py.get('p10_rejected', 0)} | {py.get('rules_failed', 0)} | {py.get('failed', 0)} |"
            )

    if not best.empty:
        fixed_pcts = []
        for year in EVAL_YEARS:
            fy = summary["years"][str(year)].get("fixed_yield")
            by = summary["years"][str(year)].get("best_yield")
            if fy and by:
                fixed_pcts.append(100 * fy / by)
        summary["fixed_pct_of_best"] = round(float(np.mean(fixed_pcts)), 2) if fixed_pcts else None
        lines.append(f"\n## Overall\n\nFixed N0 mean % of best grid (yield): **{summary['fixed_pct_of_best']}**.\n")
        for model in models:
            ms = summary["models"][model]
            lines.append(
                f"- **{model}** mean % of best (yield): **{ms.get('mean_pct_of_best')}**; "
                f"net (primary): **{ms.get('mean_pct_of_best_net')}**.\n"
            )

    lines.append("\n## Net return sensitivity (2026 prices, all seasons)\n")
    gem_rows = [r for r in run_rows if r["model"] == "gemini"]
    if gem_rows:
        sample_y = float(gem_rows[0]["yield_kg_ha"])
        sample_n = float(gem_rows[0]["plan"]["fertilizer_n_kg_ha"])
        for name, val in net_return_all_scenarios(sample_y, sample_n).items():
            lines.append(f"- Example at {sample_y} kg/ha, {sample_n} kg N/ha — **{name}**: {val} KES/ha\n")

    lines.append(grid_analysis_excerpt())

    fort = Counter()
    for model in models:
        for year in EVAL_YEARS:
            for repeat in (1, 2, 3):
                run_path = ROOT / "outputs" / "runs" / f"{year}_{model}_r{repeat}.json"
                if run_path.is_file():
                    run = json.loads(run_path.read_text(encoding="utf-8"))
                    p = run["plan"]
                    fort[sow_fortnight(p["sowing_date"])] += 1
    summary["plan_behaviour"] = {"fortnight": dict(fort)}

    lines.append(
        "\n## Limitations\n\n"
        "Assumed evaluation soil; APSIM not field trials; single cultivar; small LOO set; "
        "2026 maize and fertiliser prices applied to all seasons; POWER offsets 1986–1988; "
        "Qwen and Claude not run.\n"
    )

    fig_dir = ROOT / "outputs" / "results"
    fig_dir.mkdir(parents=True, exist_ok=True)
    if not fixed.empty and not best.empty:
        fig, ax = plt.subplots(figsize=(10, 5))
        years_plot = [y for y in EVAL_YEARS if summary["years"][str(y)].get("best_yield")]
        fx = [summary["years"][str(y)]["fixed_yield"] for y in years_plot]
        bx = [summary["years"][str(y)]["best_yield"] for y in years_plot]
        ax.plot(years_plot, fx, label="fixed N0", marker="o")
        ax.plot(years_plot, bx, label="best grid", marker="s")
        for model in models:
            ys = [summary["models"][model]["per_year"].get(str(y), {}).get("mean_yield") for y in years_plot]
            valid = [(y, v) for y, v in zip(years_plot, ys) if v is not None]
            if valid:
                ax.plot([a for a, _ in valid], [b for _, b in valid], marker="^", label=f"{model}")
        ax.set_ylabel("Yield (kg/ha)")
        ax.legend()
        fig.tight_layout()
        fig.savefig(fig_dir / "yield_by_year.png", dpi=120)
        plt.close(fig)

    out_md = ROOT / "docs" / f"results_{DATE}.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary_path = fig_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_md} and {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())