"""Download CHIRPS rain at Katumani and compare it with the station."""

import argparse
import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from agrisage_data.checks import month_sum, season_sum, year_slice
from agrisage_data.chirps import download_point
from agrisage_data.site import ROOT
from agrisage_data.station import read_met

log = logging.getLogger("check_chirps")


def _gap(model: float, observed: float) -> float:
    if observed == 0:
        return float("nan")
    return (model - observed) / observed * 100


def main():
    parser = argparse.ArgumentParser(description="Download CHIRPS and compare seasonal rain with the station")
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--res", choices=["p05", "p25"], default="p05")
    parser.add_argument("--method", choices=["gee", "files"], default="gee")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    chirps = download_point(args.start, args.end, res=args.res, method=args.method)
    station = read_met(ROOT / "data" / "raw" / "apsim" / "KATUMANI.MET")
    years = [y for y in range(args.start, args.end + 1) if y in set(station.index.year)]
    checks = ROOT / "outputs" / "checks"
    checks.mkdir(parents=True, exist_ok=True)
    if not years:
        log.info("Downloaded %s–%s (%s). No station years in that span.", args.start, args.end, args.res)
        return

    rows = []
    for year in years:
        for label, months in (("mar_may", [3, 4, 5]), ("oct_dec", [10, 11, 12])):
            observed = season_sum(station["rain"], year, months)
            model = season_sum(chirps["rain"], year, months)
            station_window = year_slice(station["rain"], year)
            chirps_window = year_slice(chirps["rain"], year)
            rows.append(
                {
                    "year": year,
                    "season": label,
                    "station_mm": round(observed),
                    "chirps_mm": round(model, 1),
                    "gap_percent": round(_gap(model, observed), 1),
                    "station_days_over_1mm": int((station_window[station_window.index.month.isin(months)] > 1).sum()),
                    "chirps_days_over_1mm": int((chirps_window[chirps_window.index.month.isin(months)] > 1).sum()),
                }
            )
    table = pd.DataFrame(rows)
    table.to_csv(checks / "chirps_vs_station.csv", index=False)
    log.info("\n%s", table.to_string(index=False))

    months = list(range(1, 13))
    fig, ax = plt.subplots(figsize=(9, 4))
    width = 0.35
    station_mean = [sum(month_sum(station["rain"], y, m) for y in years) / len(years) for m in months]
    chirps_mean = [sum(month_sum(chirps["rain"], y, m) for y in years) / len(years) for m in months]
    ax.bar([m - width / 2 for m in months], station_mean, width=width, label="Station")
    ax.bar([m + width / 2 for m in months], chirps_mean, width=width, label="CHIRPS")
    ax.set_xticks(months)
    ax.set_xlabel("Month")
    ax.set_ylabel("Mean rain (mm)")
    ax.set_title(f"Monthly rain, station and CHIRPS, {years[0]}–{years[-1]}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(checks / "chirps_monthly.png", dpi=120)
    plt.close(fig)

    lines = [
        "# CHIRPS vs the Katumani station",
        "",
        f"Resolution `{args.res}`. Gap = (CHIRPS − station) / station, in percent.",
        "A negative gap means CHIRPS is drier than the gauge.",
        "",
        table.to_string(index=False),
        "",
    ]
    (checks / "chirps_vs_station.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
