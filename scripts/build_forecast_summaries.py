"""Write seas5_<year>.json for every daily forecast on disk."""

import json
import sys

import pandas as pd

from agrisage_agents.p10_check import member_weather_paths
from agrisage_data.seas5 import build_evaluation_summary, daily_path, ensure_member_mets, list_daily_years, observed_by_year, summary_path


def year_outputs_complete(year: int) -> bool:
    if not summary_path(year).is_file():
        return False
    try:
        return len(member_weather_paths(year)) == 25
    except FileNotFoundError:
        return False


def main() -> int:
    years = list_daily_years()
    if not years:
        print("No seas5_*_daily.csv files found.", file=sys.stderr)
        return 1
    observed = observed_by_year([y for y in years if y != 2026] + list(range(2017, 2026)))
    daily_by_year = {}
    for year in years:
        path = daily_path(year)
        daily_by_year[year] = pd.read_csv(path, parse_dates=["date"])
    for year in years:
        if year_outputs_complete(year):
            summary = json.loads(summary_path(year).read_text(encoding="utf-8"))
            used = summary.get("forecast", summary).get("years_used", summary.get("years_used", []))
            print(f"Skip {year}: seas5_{year}.json and 25 member mets already present (years_used={used})")
            continue
        payload = build_evaluation_summary(year, daily_by_year, observed)
        used = payload["years_used"]
        print(f"seas5_{year}.json years_used={used}")
        if year in used:
            print(f"WARNING: {year} appears in its own years_used", file=sys.stderr)
            return 1
        try:
            paths = ensure_member_mets(year, daily_by_year, observed)
            print(f"  member mets: {len(paths)} files")
        except Exception as exc:
            print(f"  member mets skipped for {year}: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())