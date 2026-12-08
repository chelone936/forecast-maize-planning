"""Audit run and score JSON files. Writes outputs/checks/audit.md."""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

import pandas as pd

from agrisage_agents.p10_check import linear_p10
from agrisage_agents.provenance import hashes_match
from agrisage_agents.rule_check import check_plan
from agrisage_agents.schemas import Plan, RunRecord
from agrisage_agents.scoring import score_locked_plan
from agrisage_agents.soil_scenario import active_scenario_name
from agrisage_data.seas5 import season_observed
from agrisage_data.site import ROOT

RNG = random.Random(20261208)
DATE_RE = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")


def run_score_pairs() -> list[tuple[Path, Path]]:
    runs = ROOT / "outputs" / "runs"
    scores = ROOT / "outputs" / "scores"
    pairs = []
    for run_path in sorted(runs.glob("*_r*.json")):
        score_path = scores / f"{run_path.stem}.json"
        if score_path.is_file():
            pairs.append((run_path, score_path))
    return pairs


def scan_leakage(record: RunRecord, text: str) -> list[str]:
    issues = []
    year = int(record.context.year)
    cutoff = pd.Timestamp(year, 9, 1)
    try:
        observed = season_observed(year)
    except Exception:
        observed = None
    for match in DATE_RE.finditer(text):
        date = pd.Timestamp(match.group(0))
        if date.year != year and not (date.year == year + 1 and date.month <= 3):
            continue
        if date < cutoff:
            continue
        if date.year == year and date.month == 10 and date.day >= 15:
            continue
        if date.year == year and date.month == 11 and date.day <= 30:
            continue
        allowed = {f"{year}-09-01", record.plan.sowing_date}
        for rnd in record.rounds:
            allowed.add(rnd.plan.sowing_date)
        issued = record.context.forecast.issued or ""
        onset = record.context.forecast.onset_median or ""
        if str(date.date()) in allowed or str(date.date()) == issued[:10]:
            continue
        if onset and str(date.date()) == str(onset)[:10]:
            continue
        if observed is not None and date in observed.index:
            issues.append(f"date {date.date()} in prompts with observed weather available")
    return issues


def audit_pair(run_path: Path, score_path: Path, *, rescore: bool) -> list[str]:
    failures = []
    record = RunRecord.model_validate_json(run_path.read_text(encoding="utf-8"))
    score = json.loads(score_path.read_text(encoding="utf-8"))
    year = int(record.context.year)
    for field in (
        "soil_scenario",
        "apsim_version",
        "git_commit",
        "input_hashes",
        "generation_settings",
        "outcome",
    ):
        if field == "generation_settings":
            if not record.generation_settings:
                failures.append("missing generation_settings on run")
        elif not getattr(record, field, None) and field not in ("outcome",):
            failures.append(f"missing run field {field}")
    if not hashes_match(record.input_hashes, year):
        failures.append("run input_hashes mismatch disk")
    if not hashes_match(score.get("input_hashes") or {}, year):
        failures.append("score input_hashes mismatch disk")
    if record.context.forecast.source != "seas5":
        failures.append(f"forecast source {record.context.forecast.source!r}")
    if score.get("year") == 2026:
        failures.append("scored year 2026")
    if score.get("soil_scenario") != active_scenario_name():
        failures.append(f"score soil {score.get('soil_scenario')!r}")
    expected_met = f"data/processed/met/katumani_{year}.met"
    if score.get("weather_file") != expected_met:
        failures.append(f"weather_file {score.get('weather_file')!r}")
    prompt_blob = json.dumps(record.messages)
    failures.extend(scan_leakage(record, prompt_blob))
    rules = check_plan(record.plan, season_year=year)
    if record.outcome == "rules_failed":
        if rules.passed:
            failures.append("outcome rules_failed but plan passes rules now")
    elif not rules.passed:
        failures.append(f"locked plan fails rules: {rules.violations}")
    if record.simulation and len(record.simulation.per_member_yields_kg_ha) != 25:
        failures.append("simulation missing 25 member yields")
    if record.simulation:
        recomputed = linear_p10(record.simulation.per_member_yields_kg_ha)
        if abs(recomputed - float(record.simulation.p10)) > 0.1:
            failures.append("stored p10 does not match member yields")
    if rescore:
        plan = Plan.model_validate(score["plan"])
        fresh = score_locked_plan(plan, year, soil_scenario=active_scenario_name())
        if fresh["yield_kg_ha"] != score["yield_kg_ha"] or fresh.get("harvest_date") != score.get("harvest_date"):
            failures.append(
                f"re-score mismatch {score['yield_kg_ha']} vs {fresh['yield_kg_ha']}"
            )
    return failures


def main() -> int:
    pairs = run_score_pairs()
    if not pairs:
        print("No run/score pairs found.", file=sys.stderr)
    sample_size = max(5, len(pairs) // 10) if pairs else 0
    rescore_set = set(RNG.sample(range(len(pairs)), min(sample_size, len(pairs))) if pairs else [])
    lines = ["# Run audit\n", f"Pairs: {len(pairs)}. Re-score sample: {len(rescore_set)}.\n\n"]
    all_fail = 0
    for index, (run_path, score_path) in enumerate(pairs):
        fails = audit_pair(run_path, score_path, rescore=index in rescore_set)
        status = "PASS" if not fails else "FAIL"
        if fails:
            all_fail += 1
        lines.append(f"## {run_path.name}\n\n- **{status}**\n")
        for item in fails:
            lines.append(f"- {item}\n")
    overall = "PASS" if all_fail == 0 else "FAIL"
    lines.insert(1, f"Overall: **{overall}** ({all_fail} failed of {len(pairs)}).\n\n")
    out = ROOT / "outputs" / "checks" / "audit.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(lines), encoding="utf-8")
    print(f"Wrote {out} — {overall}")
    return 0 if all_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())