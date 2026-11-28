"""Score a locked plan with real weather. Not part of planning.

The coordinator and the agents must not import this module.
TODO: read the saved run, build the APSIM weather from the real season, and compare yield.
"""

import argparse
import sys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Score a locked plan after the season")
    parser.add_argument("--run", required=True, help="Path to a saved run JSON")
    args = parser.parse_args(argv)
    print(f"TODO: score {args.run} with real weather. This step is after planning and is not wired up.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
