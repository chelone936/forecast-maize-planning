"""Join POWER temperature and radiation with CHIRPS rain into an APSIM .met file."""

import argparse
import logging

import pandas as pd

from agrisage_data.chirps import download_point
from agrisage_data.met import fill_short_gaps, tav_amp, write_met
from agrisage_data.power import download
from agrisage_data.site import ROOT, load_site
from agrisage_data.station import read_met
from agrisage_data.weather import real_weather

log = logging.getLogger("make_met")

STATION_TAV = 19.1


def build_from_disk(year: int) -> pd.DataFrame:
    """One calendar year from files already saved. Temperature includes the monthly station offsets."""
    weather = real_weather(year, year, corrected=True)
    missing = weather.index[weather["rain"].isna()]
    if len(missing):
        sample = ", ".join(str(day.date()) for day in missing[:8])
        raise FileNotFoundError(
            f"CHIRPS rain on disk does not cover {year}. Missing {len(missing)} days. First dates: {sample}"
        )
    table = weather[["radn", "maxt", "mint", "rain"]].astype(float)
    return fill_short_gaps(table)


def check_met(path, year: int, lat: float) -> pd.DataFrame:
    """No missing days, ranges that make sense at Katumani, and a header that matches the table."""
    text = path.read_text(encoding="utf-8")
    header = "year day radn maxt mint rain"
    if header not in text:
        raise RuntimeError(f"{path.name} has no '{header}' line")
    if f"latitude = {lat} (DECIMAL DEGREES)" not in text:
        raise RuntimeError(f"{path.name} latitude is not {lat}")
    df = read_met(path)
    expected = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    missing = expected.difference(df.index)
    if len(df) != len(expected) or len(missing):
        sample = ", ".join(str(day.date()) for day in missing[:8])
        raise RuntimeError(f"{path.name} has {len(df)} days, expected {len(expected)}. Missing: {sample}")
    if df.isna().any().any():
        raise RuntimeError(f"{path.name} still has missing values")
    if not (df["mint"] < df["maxt"]).all():
        raise RuntimeError(f"{path.name} has a day where minimum temperature is not below maximum")
    if (df["rain"] < 0).any() or (df["rain"] > 300).any():
        raise RuntimeError(f"{path.name} rain is outside 0 to 300 mm")
    if (df["radn"] < 0).any() or (df["radn"] > 40).any():
        raise RuntimeError(f"{path.name} radiation is outside 0 to 40 MJ/m^2")
    if (df["maxt"] < 10).any() or (df["maxt"] > 45).any():
        raise RuntimeError(f"{path.name} maximum temperature is outside 10 to 45 C")
    if (df["mint"] < 0).any() or (df["mint"] > 30).any():
        raise RuntimeError(f"{path.name} minimum temperature is outside 0 to 30 C")
    tav, amp = tav_amp(df)
    if f"tav = {tav:.3f} (oC)" not in text or f"amp = {amp:.3f} (oC)" not in text:
        raise RuntimeError(f"{path.name} tav/amp do not match the daily temperatures")
    return df


def build(start: int, end: int, res: str, method: str = "gee") -> pd.DataFrame:
    power = download(f"{start}0101", f"{end}1231")
    chirps = download_point(start, end, res=res, method=method)
    joined = power[["radn", "maxt", "mint"]].join(chirps[["rain"]], how="inner")
    calendar = pd.date_range(f"{start}-01-01", f"{end}-12-31", freq="D")
    weather = joined.reindex(calendar)
    weather.index.name = "date"
    return fill_short_gaps(weather)


def main():
    parser = argparse.ArgumentParser(description="Build the Katumani APSIM weather file")
    parser.add_argument("--start", type=int, default=2001)
    parser.add_argument("--end", type=int, default=2024)
    parser.add_argument("--res", choices=["p05", "p25"], default="p05")
    parser.add_argument("--method", choices=["gee", "files"], default="gee")
    parser.add_argument("--from-disk", action="store_true", help="Use POWER and CHIRPS files already on disk")
    parser.add_argument("--year", type=int, help="Calendar year for --from-disk")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    site = load_site()

    if args.from_disk:
        if args.year is None:
            parser.error("--from-disk needs --year")
        weather = build_from_disk(args.year)
        path = ROOT / "data" / "processed" / "met" / f"katumani_{args.year}.met"
        write_met(weather, path, site["lat"])
        check_met(path, args.year, site["lat"])
        log.info("Wrote %s (%d days) from files already on disk.", path, len(weather))
        return

    weather = build(args.start, args.end, args.res, args.method)
    path = ROOT / "data" / "processed" / "met" / f"katumani_{args.start}_{args.end}.met"
    tav, amp = write_met(weather, path, site["lat"])
    log.info("Wrote %s", path)
    log.info("tav=%.3f C (station file uses %.1f). amp=%.3f C (station file uses 4.1).", tav, STATION_TAV, amp)
    flag = abs(tav - STATION_TAV) > 1.5
    if flag:
        log.warning("FLAG: tav differs from the station value 19.1 by more than 1.5 C")
    note = ROOT / "outputs" / "checks" / "met.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(
        "\n".join(
            [
                "# APSIM weather file",
                "",
                f"File: `{path.name}`",
                f"Days: {len(weather)}",
                f"tav = {tav:.3f} C. The station file uses 19.1 C.",
                f"amp = {amp:.3f} C. The station file uses 4.1 C.",
                "FLAG: tav is more than 1.5 C from 19.1." if flag else "tav is within 1.5 C of the station value.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    # Touch tav_amp so a reader can recompute the same numbers from the table.
    again, _ = tav_amp(weather)
    if abs(again - tav) > 1e-9:
        raise RuntimeError("tav written to the file does not match the table")


if __name__ == "__main__":
    main()
