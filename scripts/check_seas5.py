"""Build SEAS5 daily forecasts, correct them without the target year, and plot them."""

import argparse
import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from agrisage_data.chirps import point_path
from agrisage_data.power import output_path
from agrisage_data.seas5 import (
    bias_correct,
    corrected_path,
    daily_path,
    download,
    member_met_files,
    summary,
    system_for,
    to_daily,
)
from agrisage_data.site import ROOT, load_site

log = logging.getLogger("check_seas5")


def _load_real(start: int, end: int) -> pd.DataFrame:
    power_file = output_path(f"{start}0101", f"{end}1231")
    if not power_file.exists():
        raise FileNotFoundError(f"POWER file missing: {power_file}. Run check_power.py first.")
    power = pd.read_csv(power_file, parse_dates=["date"], index_col="date")
    frames = []
    for year in range(start, end + 1):
        path = point_path(year, "p05")
        if not path.exists():
            path = point_path(year, "p25")
        if not path.exists():
            raise FileNotFoundError(f"CHIRPS point missing for {year}. Run check_chirps.py first.")
        frames.append(pd.read_csv(path, parse_dates=["date"], index_col="date"))
    chirps = pd.concat(frames).sort_index()
    return power[["radn", "maxt", "mint"]].join(chirps[["rain"]], how="inner")


def _real_ond(real: pd.DataFrame, years) -> pd.Series:
    totals = {}
    for year in years:
        window = real.loc[pd.Timestamp(year, 10, 1):pd.Timestamp(year, 12, 31), "rain"]
        totals[year] = float(window.sum())
    return pd.Series(totals)


def main():
    parser = argparse.ArgumentParser(description="Download and check SEAS5 forecasts")
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--skip-download", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    site = load_site()
    checks = ROOT / "outputs" / "checks"
    checks.mkdir(parents=True, exist_ok=True)
    key = Path.home() / ".cdsapirc"
    years = list(range(args.start, args.end + 1))

    if not args.skip_download:
        if not key.exists():
            message = (
                "# SEAS5\n\n"
                "No Copernicus key file at ~/.cdsapirc, so no forecast was downloaded.\n"
                "Create that file yourself (it must not be committed), accept the dataset licence, then re-run this script.\n"
            )
            (checks / "seas5.md").write_text(message, encoding="utf-8")
            log.error("Missing %s. Stopped before any SEAS5 request.", key)
            return
        for year in years:
            download(year)
            to_daily(year)

    daily = {}
    for year in years:
        path = daily_path(year)
        if not path.exists():
            log.error("No daily SEAS5 file for %s", year)
            (checks / "seas5.md").write_text("# SEAS5\n\nDaily forecast files are not on disk yet.\n", encoding="utf-8")
            return
        daily[year] = pd.read_csv(path, parse_dates=["date"])

    real = _load_real(site["study_years"][0], site["study_years"][1])
    corrected = bias_correct(daily, real)
    ond = _real_ond(real, years)
    # Terciles need the whole study period, not only the years downloaded in this run.
    study = list(range(site["study_years"][0], site["study_years"][1] + 1))
    ond_all = _real_ond(real, [y for y in study if y in real.index.year])
    for year in years:
        if year not in ond_all.index:
            continue
        text = summary(year, ond_all, corrected[year], system_for(year) or "unknown")
        log.info("Summary %s: %s", year, text)
        member_met_files(year, real, corrected[year], site["lat"])

    fig, ax = plt.subplots(figsize=(10, 4))
    hits = 0
    compared = 0
    for i, year in enumerate(years):
        frame = pd.read_csv(corrected_path(year), parse_dates=["date"])
        ond_members = frame.loc[frame["date"].dt.month.isin([10, 11, 12])]
        totals = ond_members.groupby("member")["rain"].sum()
        ax.scatter([year] * len(totals), totals, s=12, color="C0")
        if year in ond.index:
            ax.scatter([year], [ond.loc[year]], color="C3", zorder=3)
            normal = float(ond.drop(labels=[year]).median()) if len(ond) > 1 else float(ond.median())
            real_side = ond.loc[year] - normal
            forecast_side = float(totals.median()) - normal
            compared += 1
            if real_side == 0 or forecast_side == 0 or (real_side > 0) == (forecast_side > 0):
                hits += 1
    ax.set_xlabel("Year")
    ax.set_ylabel("Oct–Dec rain (mm)")
    ax.set_title("SEAS5 members (blue) and CHIRPS (red)")
    fig.tight_layout()
    fig.savefig(checks / "seas5_members.png", dpi=120)
    plt.close(fig)
    lines = [
        "# SEAS5 check",
        "",
        "Blue dots are the 25 corrected members. The red dot is the CHIRPS Oct–Dec total.",
        "A year counts as 'the correct side of normal' when the member median and CHIRPS are both above, or both below, the median of the other years.",
        "",
        f"Years compared: {compared}. Median member on the correct side of normal: {hits}.",
        "",
    ]
    (checks / "seas5.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("Correct side of normal: %d of %d", hits, compared)


if __name__ == "__main__":
    main()
