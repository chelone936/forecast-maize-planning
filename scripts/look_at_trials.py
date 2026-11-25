"""List field-trial spreadsheets. Does not compare them with APSIM."""

import argparse
import logging
from pathlib import Path

import pandas as pd

from agrisage_data.site import ROOT

log = logging.getLogger("look_at_trials")


def _preview(path: Path) -> list[str]:
    lines = [f"## {path.relative_to(ROOT)}", ""]
    if path.suffix.lower() in {".xlsx", ".xls"}:
        book = pd.ExcelFile(path)
        for sheet in book.sheet_names:
            frame = pd.read_excel(book, sheet_name=sheet)
            lines.append(f"### Sheet `{sheet}` — {frame.shape[0]} rows × {frame.shape[1]} columns")
            lines.append("")
            lines.append("Columns: " + ", ".join(map(str, frame.columns)))
            lines.append("")
            lines.append(frame.head(5).to_string(index=False))
            lines.append("")
    elif path.suffix.lower() == ".csv":
        frame = pd.read_csv(path)
        lines.append(f"{frame.shape[0]} rows × {frame.shape[1]} columns")
        lines.append("")
        lines.append("Columns: " + ", ".join(map(str, frame.columns)))
        lines.append("")
        lines.append(frame.head(5).to_string(index=False))
        lines.append("")
    else:
        lines.append(f"Not a table ({path.suffix or 'no extension'}). Size {path.stat().st_size} bytes.")
        lines.append("")
    return lines


def main():
    parser = argparse.ArgumentParser(description="Describe every file in data/raw/trials")
    parser.add_argument("--start", type=int, default=2009)
    parser.add_argument("--end", type=int, default=2017)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    del args
    folder = ROOT / "data" / "raw" / "trials"
    folder.mkdir(parents=True, exist_ok=True)
    files = [p for p in sorted(folder.rglob("*")) if p.is_file()]
    checks = ROOT / "outputs" / "checks"
    checks.mkdir(parents=True, exist_ok=True)
    if not files:
        text = "# Field trials\n\n`data/raw/trials` is empty. Nothing was opened.\n"
        (checks / "trials_overview.md").write_text(text, encoding="utf-8")
        log.info("No trial files.")
        return
    lines = ["# Field trials", "", f"{len(files)} file(s) under data/raw/trials.", ""]
    for path in files:
        log.info("Reading %s", path)
        try:
            lines.extend(_preview(path))
        except Exception as exc:
            lines.append(f"## {path.relative_to(ROOT)}")
            lines.append("")
            lines.append(f"Could not open this file: {exc}")
            lines.append("")
    (checks / "trials_overview.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("Wrote outputs/checks/trials_overview.md")


if __name__ == "__main__":
    main()
