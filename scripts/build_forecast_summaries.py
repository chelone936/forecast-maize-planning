"""Write seas5_<year>.json for every daily forecast on disk."""

import sys

import pandas as pd

from agrisage_data.seas5 import build_evaluation_summary, daily_path, ensure_member_mets, list_daily_years, observed_by_year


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
    return 0


if __name__ == "__main__":
    sys.exit(main())