"""One-page supervisor brief from summary.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from agrisage_data.site import ROOT

DATE = "2026-12-08"


def main() -> int:
    summary_path = ROOT / "outputs" / "results" / "summary.json"
    if not summary_path.is_file():
        print("Run build_results.py first.", file=sys.stderr)
        return 1
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    lines = [
        "# Meeting brief — Agri-SAGE Kenya\n",
        "## What the system does\n\n",
        "LLM agents plan one Katumani short-rains season using only a 1 September SEAS5 forecast and "
        "pre-season satellite context. After the plan is locked, APSIM scores yield on observed weather. "
        "Agents never see rain or weather from 1 September onward.\n\n",
        "## What was run\n\n",
        "Evaluation years 2017–2025; Gemini and Qwen, three repeats each; evaluation soil; "
        "25-member APSIM for planning; p10 gate vs fixed reference.\n\n",
        "## Main results\n\n",
        "| Model | Mean % of best | Years beating fixed |\n| --- | ---: | ---: |\n",
    ]
    for model, data in summary.get("models", {}).items():
        lines.append(f"| {model} | {data.get('mean_pct_of_best', '—')} | {data.get('years_beating_fixed', '—')} |\n")
    lines.append(f"\nFixed plan mean % of best: {summary.get('fixed_pct_of_best', '—')}.\n\n")
    lines.append("Figures: `outputs/results/yield_by_year.png`, `outputs/results/pct_of_best.png`.\n\n")
    lines.append("## Decisions needing approval\n\nSee `docs/TODO_edeal.md` (evaluation soil, options, p10 rule, SEAS5 bias, Sentinel).\n\n")
    lines.append(
        "## Limitations\n\n"
        "Assumed soil fertility; APSIM not field trials; single cultivar; small LOO bias set; "
        "POWER offsets from 1986–1988; Claude not tested.\n\n"
    )
    lines.append("## Next steps\n\nAdd Claude; optional SEAS5 hindcasts 1993–2016; field validation if possible.\n")
    out = ROOT / "docs" / "meeting_brief.md"
    out.write_text("".join(lines), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())