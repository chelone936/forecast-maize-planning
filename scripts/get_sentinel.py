"""Download Sentinel-1 and Sentinel-2 for one date range at Katumani.

Example for the 2015 short rains:
  python scripts/get_sentinel.py --start 2015-10-01 --end 2015-12-31
"""

import argparse
import logging
import sys

from agrisage_data.sentinel import (
    S1_COLUMNS,
    S2_COLUMNS,
    readme_text,
    sentinel1_backscatter,
    sentinel2_ndvi,
    write_processed,
)
from agrisage_data.site import ROOT


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Sentinel means for a buffer around Katumani")
    parser.add_argument("--start", required=True, help="First day, inclusive, YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="Last day, inclusive, YYYY-MM-DD")
    parser.add_argument("--buffer-m", type=float, default=2000)
    parser.add_argument("--which", choices=["s2", "s1", "both"], default="both")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    s2_counts = None
    s1_rows = None
    orbit = None
    try:
        if args.which in ("s2", "both"):
            frame, s2_counts = sentinel2_ndvi(args.start, args.end, args.buffer_m)
            saved = write_processed(f"s2_ndvi_{args.start}_{args.end}.csv", frame, S2_COLUMNS)
            print(f"Sentinel-2: {len(saved)} dates")
        if args.which in ("s1", "both"):
            frame, orbit = sentinel1_backscatter(args.start, args.end, args.buffer_m)
            saved = write_processed(f"s1_backscatter_{args.start}_{args.end}.csv", frame, S1_COLUMNS)
            s1_rows = len(saved)
            print(f"Sentinel-1: {s1_rows} dates, orbit {orbit}")
    except RuntimeError as exc:
        print(exc)
        return 1
    readme = ROOT / "data" / "processed" / "sentinel" / "README.md"
    readme.write_text(
        readme_text(args.start, args.end, args.buffer_m, s2_counts, s1_rows, orbit),
        encoding="utf-8",
    )
    print(f"Saved {readme}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
