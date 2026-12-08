"""One-page supervisor brief from summary.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agrisage_data.site import ROOT

DATE = "2026-12-08"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--interim", action="store_true")
    args = parser.parse_args()
    summary_path = ROOT / "outputs" / "results" / "summary.json"
    grid_path = ROOT / "outputs" / "checks" / "grid_analysis.md"
    if not summary_path.is_file():
        print("Run build_results.py first.", file=sys.stderr)
        return 1
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    interim = args.interim or summary.get("interim")
    title = "Interim meeting brief — Agri-SAGE Kenya\n" if interim else "Meeting brief — Agri-SAGE Kenya\n"
    lines = [f"# {title.strip()}\n", f"*{'Interim' if interim else 'Final'} — {DATE}*\n\n"]
    lines.append(
        "## What the system does\n\n"
        "LLM agents plan one Katumani short-rains season from a 1 September SEAS5 forecast and "
        "pre-season satellite context only. After lock-in, APSIM scores yield on observed weather. "
        "Agents never see rain from 1 September onward.\n\n"
    )
    n_runs = summary.get("scored_agent_runs", 0)
    models = list(summary.get("models", {}).keys())
    lines.append(
        "## What was run\n\n"
        f"Evaluation years 2017–2025; **Gemini only** (Qwen and Claude on hold). "
        f"**{n_runs}** scored agent runs on disk so far; batch repeats 2–3 continue in background. "
        f"Evaluation soil; 25-member APSIM for planning; p10 gate vs fixed reference.\n\n"
    )
    lines.append("## Main results (yield; primary net return in full doc)\n\n")
    lines.append("| Model | Mean % best (yield) | Mean % best (net) | Outcomes |\n| --- | ---: | ---: | --- |\n")
    outcomes = summary.get("outcomes", {})
    oc = ", ".join(f"{k}={v}" for k, v in sorted(outcomes.items()))
    for model, data in summary.get("models", {}).items():
        lines.append(
            f"| {model} | {data.get('mean_pct_of_best', '—')} | {data.get('mean_pct_of_best_net', '—')} | {oc} |\n"
        )
    lines.append(f"\nFixed N0 mean % of best: {summary.get('fixed_pct_of_best', '—')}.\n\n")

    grid_note = "See `outputs/checks/grid_analysis.md`."
    if grid_path.is_file():
        gtext = grid_path.read_text(encoding="utf-8")
        for line in gtext.splitlines():
            if "same in most years" in line:
                grid_note = line.strip()
                break
    lines.append(f"## No-forecast grid\n\n{grid_note}\n\n")
    lines.append(
        "## Yield vs net return\n\n"
        "Yield remains the primary score. Net return uses 2026 KES prices on all seasons "
        "(see `config/economics.yaml` and `docs/decisions.md`). "
        "**Ask Dr. Alsamhi whether yield or net return should be the primary score.**\n\n"
    )
    lines.append("## Decisions needing approval\n\nSee `docs/TODO_edeal.md` (soil, options, p10, SEAS5 bias, Sentinel, primary score).\n\n")
    lines.append(
        "## Limitations\n\n"
        "Assumed soil fertility; APSIM not field trials; single cultivar; small leave-one-out bias set; "
        "2026 prices for every season; 1986–1988 temperature offsets; Qwen and Claude not run.\n\n"
    )
    lines.append(
        "## Next steps\n\n"
        "Finish Gemini repeats 1–3; add 2025 when SEAS5 passes checks; audit runs; optional Qwen/Claude later.\n"
    )
    out = ROOT / "docs" / "meeting_brief.md"
    out.write_text("".join(lines), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())