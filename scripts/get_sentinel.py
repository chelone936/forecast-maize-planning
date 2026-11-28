"""Download Sentinel-1 and Sentinel-2 summaries for the Katumani buffer."""

import argparse
import logging
import sys

from agrisage_data.sentinel import sentinel1_backscatter, sentinel2_ndvi


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Sentinel means for a buffer around Katumani")
    parser.add_argument("--start", default="2017-01-01")
    parser.add_argument("--end", default="2024-12-31")
    parser.add_argument("--buffer-m", type=float, default=2000)
    parser.add_argument("--which", choices=["s2", "s1", "both"], default="both")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        if args.which in ("s2", "both"):
            frame = sentinel2_ndvi(args.start, args.end, args.buffer_m)
            print(f"Sentinel-2: {len(frame)} dates")
        if args.which in ("s1", "both"):
            frame = sentinel1_backscatter(args.start, args.end, args.buffer_m)
            print(f"Sentinel-1: {len(frame)} dates")
    except RuntimeError as exc:
        print(exc)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
