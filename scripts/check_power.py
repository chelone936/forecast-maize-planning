"""Download NASA POWER and compare it with the Katumani station."""

import argparse
import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from agrisage_data.checks import bias_and_mae, season_sum
from agrisage_data.power import download
from agrisage_data.site import ROOT
from agrisage_data.station import read_met

log = logging.getLogger("check_power")


def main():
    parser = argparse.ArgumentParser(description="Download NASA POWER and compare it with the station")
    parser.add_argument("--start", type=int, required=True, help="First year")
    parser.add_argument("--end", type=int, required=True, help="Last year")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    power = download(f"{args.start}0101", f"{args.end}1231")
    station = read_met(ROOT / "data" / "raw" / "apsim" / "KATUMANI.MET")
    left = power.rename(columns={"radn": "radn_power", "maxt": "maxt_power", "mint": "mint_power"})
    right = station.rename(columns={name: f"{name}_station" for name in station.columns})
    overlap = left.join(right, how="inner")
    checks = ROOT / "outputs" / "checks"
    checks.mkdir(parents=True, exist_ok=True)
    if overlap.empty:
        log.info("No station days inside %s–%s. Download only. Comparison file left as it is.", args.start, args.end)
        return

    rows = []
    for label, model, observed in (
        ("maxt", overlap["maxt_power"], overlap["maxt_station"]),
        ("mint", overlap["mint_power"], overlap["mint_station"]),
        ("radn", overlap["radn_power"], overlap["radn_station"]),
    ):
        bias, mae = bias_and_mae(model, observed)
        rows.append({"variable": label, "mean_difference": round(bias, 3), "mean_abs_difference": round(mae, 3), "days": int(model.notna().sum())})
    table = pd.DataFrame(rows)
    table.to_csv(checks / "power_vs_station.csv", index=False)
    log.info("\n%s", table.to_string(index=False))

    fig, axes = plt.subplots(1, 3, figsize=(10, 3.5))
    for ax, (label, unit) in zip(axes, (("maxt", "C"), ("mint", "C"), ("radn", "MJ/m2"))):
        ax.scatter(overlap[f"{label}_station"], overlap[f"{label}_power"], s=8, alpha=0.5)
        vals = pd.concat([overlap[f"{label}_power"], overlap[f"{label}_station"]]).dropna()
        lo, hi = float(vals.min()), float(vals.max())
        ax.plot([lo, hi], [lo, hi], color="black", linewidth=0.8)
        ax.set_xlabel(f"Station {label} ({unit})")
        ax.set_ylabel(f"POWER {label}")
        ax.set_title(label)
    fig.tight_layout()
    fig.savefig(checks / "power_scatter.png", dpi=120)
    plt.close(fig)

    years = sorted(set(overlap.index.year))
    rain_rows = []
    for year in years:
        rain_rows.append(
            {
                "year": year,
                "station_mar_may": round(season_sum(station["rain"], year, [3, 4, 5]), 1),
                "power_mar_may": round(season_sum(power["rain_power"], year, [3, 4, 5]), 1),
                "station_oct_dec": round(season_sum(station["rain"], year, [10, 11, 12]), 1),
                "power_oct_dec": round(season_sum(power["rain_power"], year, [10, 11, 12]), 1),
            }
        )
    rain = pd.DataFrame(rain_rows)
    rain.to_csv(checks / "power_rain.csv", index=False)
    fig, ax = plt.subplots(figsize=(7, 4))
    x = range(len(rain))
    ax.bar([i - 0.15 for i in x], rain["station_oct_dec"], width=0.3, label="Station Oct–Dec")
    ax.bar([i + 0.15 for i in x], rain["power_oct_dec"], width=0.3, label="POWER Oct–Dec")
    ax.set_xticks(list(x))
    ax.set_xticklabels(rain["year"])
    ax.set_ylabel("Rain (mm)")
    ax.set_title("Oct–Dec rain, POWER and the station")
    ax.legend()
    fig.tight_layout()
    fig.savefig(checks / "power_rain.png", dpi=120)
    plt.close(fig)

    missing = power[["radn", "maxt", "mint", "rain_power"]].isna()
    missing_days = int(missing.any(axis=1).sum())
    lines = [
        "# POWER vs the Katumani station",
        "",
        f"POWER download {args.start}–{args.end}. Comparison uses the days that also exist in the station file ({len(overlap)} days).",
        "",
        "Mean difference is POWER minus the station. A positive temperature difference means POWER is warmer.",
        "",
        table.to_string(index=False),
        "",
        rain.to_string(index=False),
        "",
        f"Missing POWER values in this download: {missing_days} days.",
        "",
    ]
    elev_path = ROOT / "data" / "raw" / "power" / f"katumani_power_{args.start}0101_{args.end}1231.elevation.txt"
    if elev_path.exists():
        lines.insert(-2, f"POWER grid-cell elevation: {elev_path.read_text(encoding='utf-8').strip()} m. The site file says 1600 m.")
    (checks / "power_vs_station.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("Wrote outputs/checks/power_vs_station.md")


if __name__ == "__main__":
    main()
