"""Validate SEAS5 summaries and member weather. Writes outputs/checks/forecast_inputs.md."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from agrisage_data.seas5 import (
    climatology_jan_mar,
    daily_path,
    list_daily_years,
    monthly_correct_daily,
    observed_by_year,
    season_observed,
    summary_path,
)
from agrisage_data.site import ROOT
from agrisage_data.station import read_met

TOL = 0.01
MEMBER_COUNT = 25


def _season_observed_met(year: int) -> pd.DataFrame:
    path = ROOT / "data" / "processed" / "met" / f"katumani_{year}.met"
    if not path.is_file():
        raise FileNotFoundError(path)
    return read_met(path)


def max_ond_rain_other_years(exclude: int, years: list[int]) -> float:
    best = 0.0
    for year in years:
        if year == exclude:
            continue
        met = _season_observed_met(year)
        total = float(met.loc[f"{year}-10-01":f"{year}-12-31", "rain"].sum())
        best = max(best, total)
    return best


def check_year(
    year: int,
    daily_by_year: dict[int, pd.DataFrame],
    observed_years: dict[int, pd.DataFrame],
    all_years: list[int],
) -> tuple[list[str], list[str]]:
    """Return (failures, warnings)."""
    failures: list[str] = []
    warnings: list[str] = []
    summary_file = summary_path(year)
    if not summary_file.is_file():
        failures.append(f"{year}: missing {summary_file.name}")
        return failures, warnings
    payload = json.loads(summary_file.read_text(encoding="utf-8"))
    forecast = payload.get("forecast", payload)
    years_used = forecast.get("years_used") or []
    if year in years_used:
        failures.append(f"{year}: target year appears in years_used={years_used}")

    folder = ROOT / "data" / "processed" / "met" / "seas5" / str(year)
    members = sorted(folder.glob("member_*.met"))
    if len(members) != MEMBER_COUNT:
        failures.append(f"{year}: expected {MEMBER_COUNT} member mets, found {len(members)}")
        return failures, warnings

    observed_met = _season_observed_met(year)
    clim = climatology_jan_mar(year)
    start = pd.Timestamp(year, 1, 1)
    end = pd.Timestamp(year + 1, 3, 31)
    expected_days = pd.date_range(start, end, freq="D")

    corrected, _, _ = monthly_correct_daily(year, daily_by_year[year], daily_by_year, observed_years)
    corrected = corrected.copy()
    corrected["date"] = pd.to_datetime(corrected["date"])
    ond = corrected.loc[
        (corrected["date"].dt.year == year) & (corrected["date"].dt.month.isin([10, 11, 12]))
    ]
    if (ond["rain"] < 0).any():
        failures.append(f"{year}: negative corrected Oct–Dec rain in daily table")
    max_other = max_ond_rain_other_years(year, all_years)
    member_totals = ond.groupby("member")["rain"].sum()
    for member, total in member_totals.items():
        if float(total) > 3.0 * max_other:
            warnings.append(
                f"{year} member {member}: Oct–Dec rain {float(total):.1f} mm > 3× other-years max {max_other:.1f} mm"
            )

    leak_start = pd.Timestamp(year, 9, 1)
    clim_start = pd.Timestamp(year + 1, 1, 1)
    clim_end = pd.Timestamp(year + 1, 3, 31)

    for member_path in members:
        met = read_met(member_path)
        missing = expected_days.difference(met.index)
        if len(missing):
            failures.append(f"{year} {member_path.name}: missing {len(missing)} days in season span")
            continue
        for date in expected_days:
            if date < leak_start:
                continue
            row_m = met.loc[date]
            if date <= pd.Timestamp(year, 12, 31):
                row_o = observed_met.loc[date]
                if all(abs(float(row_m[c]) - float(row_o[c])) <= TOL for c in ("rain", "maxt", "mint", "radn")):
                    failures.append(
                        f"{year} {member_path.name} {date.date()}: matches observed on all variables (leakage)"
                    )
            else:
                row_c = clim.loc[date]
                if any(abs(float(row_m[c]) - float(row_c[c])) > TOL for c in ("rain", "maxt", "mint", "radn")):
                    failures.append(
                        f"{year} {member_path.name} {date.date()}: Jan–Mar Y+1 does not match climatology"
                    )

    return failures, warnings


def forecast_check_context():
    """Load daily and observed tables once for per-year checks."""
    years = [y for y in list_daily_years() if y >= 2017]
    if not years:
        return {}, {}, []
    daily_by_year = {y: pd.read_csv(daily_path(y), parse_dates=["date"]) for y in years}
    obs_years = observed_by_year([y for y in range(2017, 2027) if y != 2026] + [y for y in years if y != 2026])
    return daily_by_year, obs_years, years


def year_forecast_ready(year: int, daily_by_year: dict, obs_years: dict, disk_years: list[int]) -> bool:
    if year == 2026:
        return False
    if year not in daily_by_year:
        return False
    fails, _ = check_year(year, daily_by_year, obs_years, [y for y in disk_years if y <= 2025 or y == year])
    return len(fails) == 0


def ready_evaluation_years(eval_years: list[int] | None = None) -> set[int]:
    eval_years = eval_years or list(range(2017, 2026))
    daily_by_year, obs_years, disk_years = forecast_check_context()
    return {y for y in eval_years if year_forecast_ready(y, daily_by_year, obs_years, disk_years)}


def main() -> int:
    daily_by_year, obs_years, years = forecast_check_context()
    if not years:
        print("No forecast years on disk.", file=sys.stderr)
        return 1
    checks_dir = ROOT / "outputs" / "checks"
    checks_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# Forecast input checks\n"]
    all_fail: list[str] = []
    all_warn: list[str] = []
    required = list(range(2017, 2027))
    for year in required:
        if year not in years:
            all_fail.append(f"{year}: daily CSV not on disk")
            lines.append(f"## {year}\n\n- **FAIL:** daily CSV not on disk\n")
            continue
        fails, warns = check_year(year, daily_by_year, obs_years, [y for y in years if y <= 2025 or y == year])
        all_fail.extend(fails)
        all_warn.extend(warns)
        status = "PASS" if not fails else "FAIL"
        lines.append(f"## {year}\n\n- **{status}** ({len(fails)} failures, {len(warns)} warnings)\n")
        for item in fails:
            lines.append(f"- FAIL: {item}\n")
        for item in warns:
            lines.append(f"- WARN: {item}\n")
    overall = "PASS" if not all_fail else "FAIL"
    lines.insert(1, f"Overall: **{overall}** — {len(all_fail)} failures, {len(all_warn)} warnings.\n\n")
    out = checks_dir / "forecast_inputs.md"
    out.write_text("".join(lines), encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)} — {overall}")
    if all_warn:
        for item in all_warn:
            print(f"WARN: {item}", file=sys.stderr)
    if all_fail:
        for item in all_fail:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())