"""Verify numbers in results doc against summary.json and source files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from agrisage_data.site import ROOT

DATE = "2026-12-08"


def chirps_oct_dec(year: int) -> float | None:
    path = ROOT / "data" / "raw" / "chirps" / "gee" / f"chirps_{year}.csv"
    if not path.is_file():
        return None
    frame = pd.read_csv(path, parse_dates=["date"], index_col="date")
    return round(float(frame.loc[f"{year}-10-01":f"{year}-12-31", "rain"].sum()), 2)


def main() -> int:
    results = ROOT / "docs" / f"results_{DATE}.md"
    summary_path = ROOT / "outputs" / "results" / "summary.json"
    scores = ROOT / "outputs" / "scores"
    if not results.is_file() or not summary_path.is_file():
        print("Missing results doc or summary.json", file=sys.stderr)
        return 1
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    text = results.read_text(encoding="utf-8")
    failures = []

    for year, row in summary.get("years", {}).items():
        rain = chirps_oct_dec(int(year))
        if rain is not None and row.get("rain_mm") != rain:
            failures.append(f"rain {year}: summary {row.get('rain_mm')} vs CHIRPS {rain}")
        for key in (
            "fixed_yield",
            "best_yield",
            "gemini_mean_yield",
            "gemini_pct_of_best_yield",
        ):
            val = row.get(key)
            if val is None:
                continue
            sval = str(val)
            if f"| {year} |" in text and sval not in text:
                failures.append(f"doc missing {year} {key}={sval}")

    best_path = scores / "reference_best.csv"
    if best_path.is_file():
        best = pd.read_csv(best_path)
        for year, row in summary.get("years", {}).items():
            if row.get("best_yield") is None:
                continue
            src = best.loc[best["year"] == int(year), "yield_kg_ha"]
            if len(src) and round(float(src.iloc[0]), 2) != row["best_yield"]:
                failures.append(f"best_yield {year} summary vs csv")

    for model, mdata in summary.get("models", {}).items():
        mean_pct = mdata.get("mean_pct_of_best")
        if mean_pct is not None and str(mean_pct) not in text:
            failures.append(f"model {model} mean_pct {mean_pct} not in doc")

    scored = summary.get("scored_agent_runs")
    if scored is not None and str(scored) not in text:
        failures.append(f"scored_agent_runs {scored} not in doc")

    audit = ROOT / "outputs" / "checks" / "audit.md"
    audit.parent.mkdir(parents=True, exist_ok=True)
    block = (
        f"\n## Results doc number check\n\n"
        f"{'PASS' if not failures else 'FAIL'} — {len(failures)} mismatches.\n"
    )
    for item in failures:
        block += f"- {item}\n"
    if audit.is_file():
        audit.write_text(audit.read_text(encoding="utf-8") + block, encoding="utf-8")
    else:
        audit.write_text("# Audit\n" + block, encoding="utf-8")
    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    print("Results doc check PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())