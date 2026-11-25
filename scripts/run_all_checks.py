"""Run every check script and collect the short write-ups."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
CHECKS = ROOT / "outputs" / "checks"

STEPS = [
    ("Station", [PY, "scripts/explore_station.py", "--start", "1986", "--end", "1988"], "station.md"),
    ("POWER", [PY, "scripts/check_power.py", "--start", "1986", "--end", "1988"], "power_vs_station.md"),
    ("CHIRPS", [PY, "scripts/check_chirps.py", "--start", "1986", "--end", "1988"], "chirps_vs_station.md"),
    ("Soil", [PY, "scripts/check_soil.py", "--start", "2001", "--end", "2024"], "soil.md"),
    ("SEAS5", [PY, "scripts/check_seas5.py", "--start", "2001", "--end", "2024"], "seas5.md"),
    ("Trials", [PY, "scripts/look_at_trials.py", "--start", "2009", "--end", "2017"], "trials_overview.md"),
]


def main():
    parser = argparse.ArgumentParser(description="Re-run the data checks and write SUMMARY.md")
    parser.add_argument("--start", type=int, default=1986)
    parser.add_argument("--end", type=int, default=2024)
    args = parser.parse_args()
    del args
    CHECKS.mkdir(parents=True, exist_ok=True)
    parts = ["# Data check summary", ""]
    for title, command, filename in STEPS:
        print("running", " ".join(command[1:]), flush=True)
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
        note = CHECKS / filename
        parts.append(f"## {title}")
        parts.append("")
        if result.returncode != 0:
            parts.append(f"This step failed (exit {result.returncode}).")
            parts.append("")
            parts.append("```")
            parts.append((result.stderr or result.stdout)[-2000:])
            parts.append("```")
        elif note.exists():
            parts.append(note.read_text(encoding="utf-8"))
        else:
            parts.append("The step finished but did not write a note.")
        parts.append("")
    (CHECKS / "SUMMARY.md").write_text("\n".join(parts), encoding="utf-8")
    print(f"Wrote {CHECKS / 'SUMMARY.md'}")


if __name__ == "__main__":
    main()
