"""Read the Katumani station file and save a rain summary."""

import argparse
import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from agrisage_data.checks import month_sum, round_mm, season_sum, year_slice
from agrisage_data.site import ROOT
from agrisage_data.station import read_met

log = logging.getLogger("explore_station")


def main():
    parser = argparse.ArgumentParser(description="Summarise the Katumani station .met file")
    parser.add_argument("--start", type=int, default=1986)
    parser.add_argument("--end", type=int, default=1988)
    parser.add_argument("--met", default=str(ROOT / "data" / "raw" / "apsim" / "KATUMANI.MET"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    df = read_met(args.met)
    out_csv = ROOT / "data" / "processed" / "station_katumani.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv)
    log.info("Wrote %s (%d days, %s to %s)", out_csv, len(df), df.index.min().date(), df.index.max().date())

    rows = []
    for year in range(args.start, args.end + 1):
        rain = year_slice(df["rain"], year)
        rows.append(
            {
                "year": year,
                "mar_may_mm": round_mm(season_sum(df["rain"], year, [3, 4, 5])),
                "oct_dec_mm": round_mm(season_sum(df["rain"], year, [10, 11, 12])),
                "year_mm": round_mm(float(rain.sum())),
                "days_over_1mm": int((rain > 1).sum()),
            }
        )
    summary = pd.DataFrame(rows)
    checks = ROOT / "outputs" / "checks"
    checks.mkdir(parents=True, exist_ok=True)
    summary_path = checks / "station_summary.csv"
    summary.to_csv(summary_path, index=False)
    log.info("Summary:\n%s", summary.to_string(index=False))

    months = list(range(1, 13))
    fig, ax = plt.subplots(figsize=(9, 4))
    width = 0.25
    for i, year in enumerate(range(args.start, args.end + 1)):
        totals = [month_sum(df["rain"], year, m) for m in months]
        ax.bar([m + (i - 1) * width for m in months], totals, width=width, label=str(year))
    ax.set_xticks(months)
    ax.set_xlabel("Month")
    ax.set_ylabel("Rain (mm)")
    ax.set_title(f"Katumani station rain, {args.start}–{args.end}")
    ax.legend()
    fig.tight_layout()
    chart = checks / "station_rain.png"
    fig.savefig(chart, dpi=120)
    plt.close(fig)
    log.info("Wrote %s and %s", summary_path, chart)

    focus = df.loc[pd.Timestamp(args.start, 1, 1):pd.Timestamp(args.end, 12, 31), "radn"]
    oct_mean = sum(month_sum(df["rain"], y, 10) for y in range(args.start, args.end + 1)) / (args.end - args.start + 1)
    nov_mean = sum(month_sum(df["rain"], y, 11) for y in range(args.start, args.end + 1)) / (args.end - args.start + 1)
    dec_mean = sum(month_sum(df["rain"], y, 12) for y in range(args.start, args.end + 1)) / (args.end - args.start + 1)
    text = "\n".join(
        [
            "# Katumani station",
            "",
            f"Daily record used here: {args.start}–{args.end}.",
            "",
            summary.to_string(index=False),
            "",
            f"Mean October rain {oct_mean:.1f} mm, November {nov_mean:.1f} mm, December {dec_mean:.1f} mm.",
            f"Mean daily radiation {float(focus.mean()):.2f} MJ/m²/day.",
            "",
            "The forecast is issued on 1 September for the October–December season. October is the first month of that season, not the month the forecast is issued.",
            "",
        ]
    )
    (checks / "station.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
