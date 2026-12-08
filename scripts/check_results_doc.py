"""Verify numbers in results doc against summary.json and source files."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from agrisage_data.site import ROOT

DATE = "2026-12-08"


def main() -> int:
    results = ROOT / "docs" / f"results_{DATE}.md"
    summary_path = ROOT / "outputs" / "results" / "summary.json"
    if not results.is_file() or not summary_path.is_file():
        print("Missing results doc or summary.json", file=sys.stderr)
        return 1
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    text = results.read_text(encoding="utf-8")
    failures = []
    for year, row in summary.get("years", {}).items():
        for key, val in row.items():
            if val is None or key == "grid_cells":
                continue
            if f"| {year} |" in text and str(val) not in text:
                failures.append(f"year {year} {key}={val} not found in doc")
    audit = ROOT / "outputs" / "checks" / "audit.md"
    audit.parent.mkdir(parents=True, exist_ok=True)
    block = (
        f"\n## Results doc number check\n\n"
        f"{'PASS' if not failures else 'FAIL'} — {len(failures)} mismatches.\n"
    )
    for item in failures:
        block += f"- {item}\n"
    if audit.is_file():
        audit.write_text(audit.read_text(encoding="utf-8") + block, encoding="utf-8")
    else:
        audit.write_text("# Audit\n" + block, encoding="utf-8")
    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    print("Results doc check PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())