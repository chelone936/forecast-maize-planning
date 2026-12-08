"""Score a locked plan with real weather. Not part of planning."""

import argparse
import sys
from pathlib import Path

from agrisage_agents.scoring import score_run_file
from agrisage_data.site import ROOT


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Score a locked plan after the season")
    parser.add_argument("--run", required=True, help="Path to a saved run JSON")
    parser.add_argument("--out", default="", help="Optional output JSON path")
    args = parser.parse_args(argv)
    run_path = Path(args.run)
    if not run_path.is_file():
        print(f"Run file not found: {run_path}", file=sys.stderr)
        return 1
    try:
        dest = Path(args.out) if args.out else None
        out = score_run_file(run_path, dest)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    try:
        print(f"Wrote {out.relative_to(ROOT)}")
    except ValueError:
        print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())