"""Join POWER temperature and radiation with CHIRPS rain into an APSIM .met file."""

import argparse
import logging

import pandas as pd

from agrisage_data.chirps import download_point
from agrisage_data.met import fill_short_gaps, tav_amp, write_met
from agrisage_data.power import download
from agrisage_data.site import ROOT, load_site

log = logging.getLogger("make_met")

STATION_TAV = 19.1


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
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    weather = build(args.start, args.end, args.res, args.method)
    site = load_site()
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
