"""One planning loop. --fake uses canned replies and does not call a model or APSIM."""

import argparse
import sys
from datetime import datetime

from agrisage_agents.coordinator import coordinate
from agrisage_agents.data_access import get_season_context
from agrisage_agents.llm import FakeLLMClient
from agrisage_agents.schemas import ForecastSummary, RunRecord, SeasonContext
from agrisage_data.site import ROOT


def load_context(year: int) -> SeasonContext:
    try:
        return get_season_context(year)
    except FileNotFoundError:
        print("No SEAS5 file for this year. The numbers below are a demo, not a forecast.")
        return SeasonContext(
            year=year,
            forecast=ForecastSummary(
                year=year,
                issued=f"{year}-09-01",
                chance_dry=0.3,
                chance_normal=0.4,
                chance_wet=0.3,
                median_rain_mm=250,
                members=25,
                source="demo",
            ),
        )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Plan one Katumani season")
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--fake", action="store_true")
    parser.add_argument("--demo-revision", action="store_true", help="First plan uses density 6, then revises to 4.0")
    args = parser.parse_args(argv)
    if not args.fake:
        print("TODO: a real model is not connected. Re-run with --fake.")
        return 0
    context = load_context(args.year)
    record = coordinate(context, FakeLLMClient(revise_density=args.demo_revision))
    folder = ROOT / "outputs" / "runs"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    path = folder / f"{args.year}_{stamp}.json"
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    print_demo(record, path)
    return 0


def print_demo(record: RunRecord, path) -> None:
    print("Climate brief")
    print(f"  {record.brief.summary}")
    print(f"  Confidence: {record.brief.confidence}")
    print()
    for turn in record.rounds:
        plan = turn.plan
        print("Plan")
        print(f"  {plan.variety}, sow {plan.sowing_date}, {plan.density_per_m2} plants/m2, N {plan.fertilizer_n_kg_ha}")
        print(f"  {plan.rationale}")
        print()
        print("Rule check")
        if turn.rule_check.passed:
            print("  Passed.")
        else:
            print("  Failed. " + " ".join(turn.rule_check.violations))
        print()
        if turn.expert is not None:
            print("Expert review")
            if turn.expert.approved:
                print("  Approved.")
            else:
                print("  Not approved. " + " ".join(turn.expert.concerns))
            print()
    print("Simulation summary")
    if record.simulation is None:
        print("  Not run.")
    else:
        print(f"  Median {record.simulation.median:.0f} kg/ha across 25 members. {record.simulation.notes}")
    print()
    print("Decision")
    print(f"  {record.decision.action.capitalize()}. {record.decision.reason}")
    print()
    plan = record.plan
    print(
        f"Locked {plan.variety} at {plan.density_per_m2} plants/m2, sown {plan.sowing_date}, "
        f"after {record.decision.iteration} revision(s). Saved {path.name}."
    )


if __name__ == "__main__":
    sys.exit(main())
