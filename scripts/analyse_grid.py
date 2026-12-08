"""Reference grid analysis (yield and net return). Writes outputs/checks/grid_analysis.md."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from agrisage_agents.economics import break_even_extra_yield_kg_ha, scenario_names
from agrisage_agents.scoring import attach_economics, economics_missing
from agrisage_data.site import ROOT

EVAL_YEARS = list(range(2017, 2026))
SOW_MD = ["10-15", "11-01", "11-15", "11-30"]
DENSITIES = [1.1, 2.18, 4.22]
NITROGEN = [0, 120]
CELLS_PER_YEAR = len(SOW_MD) * len(DENSITIES) * len(NITROGEN)
SCORE_METRIC = {"yield": "yield_kg_ha", "primary": "net_return_primary", "subsidised_n": "net_return_subsidised_n"}


def norm_key(row: dict) -> tuple:
    plan = row["plan"]
    sow = str(plan["sowing_date"])
    md = sow[5:] if len(sow) >= 10 else sow
    return (md, float(plan["density_per_m2"]), float(plan["fertilizer_n_kg_ha"]))


def cell_sort_key(key: tuple) -> tuple:
    md, density, nitrogen = key
    return (md, density, nitrogen)


def load_grid_frame(scores: Path) -> pd.DataFrame:
    grid_dir = scores / "grid"
    rows = []
    for path in sorted(grid_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if economics_missing(payload):
            payload = attach_economics(payload)
            path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        rows.append(payload)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def ready_years(frame: pd.DataFrame) -> list[int]:
    years = []
    for year in EVAL_YEARS:
        if year == 2026:
            continue
        sub = frame[frame["year"] == year]
        if len(sub) == CELLS_PER_YEAR:
            years.append(year)
    return years


def best_cell_per_year(frame: pd.DataFrame, years: list[int], metric: str) -> pd.DataFrame:
    col = SCORE_METRIC[metric]
    records = []
    for year in years:
        sub = frame[frame["year"] == year]
        hit = sub.loc[sub[col].astype(float).idxmax()]
        plan = hit["plan"]
        records.append(
            {
                "year": year,
                "sowing_date": plan["sowing_date"],
                "density_per_m2": plan["density_per_m2"],
                "fertilizer_n_kg_ha": plan["fertilizer_n_kg_ha"],
                "value": float(hit[col]),
            }
        )
    return pd.DataFrame(records)


def loo_static_cell(frame: pd.DataFrame, years: list[int], metric: str) -> dict[int, tuple]:
    col = SCORE_METRIC[metric]
    chosen: dict[int, tuple] = {}
    all_keys = {norm_key(row.to_dict()) for _, row in frame.iterrows()}
    for year in years:
        other_years = [y for y in years if y != year]
        means = []
        for key in all_keys:
            matching = []
            for oy in other_years:
                hit = row_for_norm(frame, oy, key)
                if hit:
                    matching.append(float(hit[col]))
            if len(matching) != len(other_years):
                continue
            means.append((sum(matching) / len(matching), key))
        if not means:
            continue
        means.sort(key=lambda item: (-item[0], cell_sort_key(item[1])))
        chosen[year] = means[0][1]
    return chosen


def row_for_norm(frame: pd.DataFrame, year: int, key: tuple) -> dict | None:
    sub = frame[frame["year"] == year]
    for _, row in sub.iterrows():
        if norm_key(row.to_dict()) == key:
            return row.to_dict()
    return None


def extend_reference_fixed(frame: pd.DataFrame, years: list[int], scores: Path) -> None:
    fixed_dir = scores / "fixed"
    base_rows = []
    for path in sorted(fixed_dir.glob("fixed*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if economics_missing(payload):
            payload = attach_economics(payload)
        tag = "fixed_experiment_sensitivity" if "experiment" in path.name else "fixed"
        payload["plan_type"] = tag
        base_rows.append(payload)
    loo_yield = loo_static_cell(frame, years, "yield")
    loo_net = loo_static_cell(frame, years, "primary")
    extra_types: list[tuple[str, dict]] = []
    for year in years:
        n120 = row_for_norm(frame, year, ("10-15", 4.22, 120.0))
        if n120:
            n120["plan_type"] = "fixed_n120"
            extra_types.append((f"fixed_n120_{year}", n120))
        ly = loo_yield.get(year)
        if ly:
            hit = row_for_norm(frame, year, ly)
            if hit:
                hit = dict(hit)
                hit["plan_type"] = "best_static_loo_yield"
                extra_types.append((f"best_static_loo_yield_{year}", hit))
        ln = loo_net.get(year)
        if ln:
            hit = row_for_norm(frame, year, ln)
            if hit:
                hit = dict(hit)
                hit["plan_type"] = "best_static_loo_net"
                extra_types.append((f"best_static_loo_net_{year}", hit))
    rows_out = []
    for row in base_rows:
        rows_out.append(row)
    for _, row in extra_types:
        rows_out.append(row)
    if rows_out:
        out = scores / "reference_fixed.csv"
        pd.DataFrame(rows_out).to_csv(out, index=False)
        print(f"Wrote {out} with plan_type rows ({len(rows_out)})")


def main() -> int:
    scores = ROOT / "outputs" / "scores"
    frame = load_grid_frame(scores)
    if frame.empty:
        print("No grid JSON on disk.", file=sys.stderr)
        return 1
    years = ready_years(frame)
    lines = ["# Reference grid analysis\n", f"Years with full grid ({CELLS_PER_YEAR} cells): {years}\n\n"]
    if not years:
        print("No complete grid years.", file=sys.stderr)
        return 1

    for metric_name, label in (("yield", "Yield (kg/ha)"), ("primary", "Net return — primary (KES/ha)"), ("subsidised_n", "Net return — subsidised N (KES/ha)")):
        col = SCORE_METRIC[metric_name]
        lines.append(f"## Best cell per year — {label}\n\n")
        best_df = best_cell_per_year(frame, years, metric_name)
        lines.append("| Year | Sow | Density | N | Value |\n| ---: | --- | ---: | ---: | ---: |\n")
        for _, r in best_df.iterrows():
            lines.append(
                f"| {int(r['year'])} | {r['sowing_date']} | {r['density_per_m2']} | "
                f"{int(r['fertilizer_n_kg_ha'])} | {r['value']:.2f} |\n"
            )
        keys = [
            (str(r["sowing_date"])[5:], float(r["density_per_m2"]), float(r["fertilizer_n_kg_ha"]))
            for _, r in best_df.iterrows()
        ]
        counts = Counter(keys)
        top_key, top_n = counts.most_common(1)[0]
        half = len(years) // 2
        same_most = top_n > half
        lines.append(
            f"\nMost common best cell: {top_key} wins **{top_n}/{len(years)}** years. "
            f"Best cell is the same in most years: **{'yes' if same_most else 'no'}** (needs >{half}).\n\n"
        )

        rank_rows = []
        all_keys = {norm_key(row.to_dict()) for _, row in frame.iterrows()}
        for key in all_keys:
            vals = []
            for year in years:
                hit = row_for_norm(frame[frame["year"].isin(years)], year, key)
                if hit:
                    vals.append(float(hit[col]))
            if len(vals) == len(years):
                rank_rows.append((sum(vals) / len(vals), key))
        rank_rows.sort(key=lambda item: (-item[0], cell_sort_key(item[1])))
        lines.append("### Cells ranked by mean over years\n\n")
        for mean_val, key in rank_rows:
            lines.append(f"- {key}: **{mean_val:.2f}**\n")
        lines.append("\n")

        loo = loo_static_cell(frame, years, metric_name)
        pcts = []
        lines.append("### Leave-one-out static plan (% of best per year)\n\n")
        lines.append("| Year | LOO cell | Value in Y | Best | % of best |\n| ---: | --- | ---: | ---: | ---: |\n")
        for year in years:
            key = loo.get(year)
            if not key:
                continue
            hit = row_for_norm(frame, year, key)
            best_val = float(best_df.loc[best_df["year"] == year, "value"].iloc[0])
            val = float(hit[col]) if hit else float("nan")
            pct = round(100 * val / best_val, 2) if best_val else None
            if pct is not None:
                pcts.append(pct)
            lines.append(f"| {year} | {key} | {val:.2f} | {best_val:.2f} | {pct} |\n")
        if pcts:
            lines.append(f"\nMean % of best (LOO static): **{sum(pcts)/len(pcts):.2f}**.\n\n")

    lines.append("## Break-even extra yield for 120 kg N/ha\n\n")
    for scenario in scenario_names():
        be = break_even_extra_yield_kg_ha(120, scenario)
        lines.append(f"- **{scenario}**: {be:.2f} kg/ha extra yield needed\n")

    lines.append("\n## N120 vs N0 on net return at 4.22 plants/m² (by sowing date)\n\n")
    for scenario in ("primary", "subsidised_n"):
        col = SCORE_METRIC[scenario]
        lines.append(f"### {scenario}\n\n")
        for md in SOW_MD:
            wins = 0
            for year in years:
                sub = frame[frame["year"] == year]
                n0 = sub[(sub["plan"].apply(lambda p: str(p["sowing_date"]).endswith(f"-{md}"))) & (sub["plan"].apply(lambda p: abs(float(p["density_per_m2"]) - 4.22) < 0.01)) & (sub["plan"].apply(lambda p: float(p["fertilizer_n_kg_ha"]) == 0))]
                n120 = sub[(sub["plan"].apply(lambda p: str(p["sowing_date"]).endswith(f"-{md}"))) & (sub["plan"].apply(lambda p: abs(float(p["density_per_m2"]) - 4.22) < 0.01)) & (sub["plan"].apply(lambda p: float(p["fertilizer_n_kg_ha"]) == 120))]
                if n0.empty or n120.empty:
                    continue
                if float(n120.iloc[0][col]) > float(n0.iloc[0][col]):
                    wins += 1
            lines.append(f"- {md}: **{wins}/{len(years)}** years N120 beats N0\n")
        lines.append("\n")

    out = ROOT / "outputs" / "checks" / "grid_analysis.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(lines), encoding="utf-8")
    print(f"Wrote {out}")
    extend_reference_fixed(frame, years, scores)
    return 0


if __name__ == "__main__":
    sys.exit(main())