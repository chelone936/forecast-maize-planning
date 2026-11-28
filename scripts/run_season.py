"""One planning loop. --fake uses canned replies and does not call a model or APSIM."""

import argparse
import sys
from datetime import datetime

from agrisage_agents.coordinator import coordinate
from agrisage_agents.data_access import get_season_context
from agrisage_agents.llm import FakeLLMClient
from agrisage_agents.schemas import ForecastSummary, SeasonContext
from agrisage_data.site import ROOT


def load_context(year: int) -> SeasonContext:
    try:
        return get_season_context(year)
    except FileNotFoundError as exc:
        print(f"{exc} Using a demo context marked source=demo. These numbers are not a forecast.")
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
    args = parser.parse_args(argv)
    if not args.fake:
        print("TODO: a real model is not connected. Re-run with --fake.")
        return 0
    context = load_context(args.year)
    record = coordinate(context, FakeLLMClient())
    print(f"year {record.context.year} source {record.context.forecast.source}")
    print(f"climate: {record.brief.summary}")
    print(
        f"plan: {record.plan.variety}, sow {record.plan.sowing_date}, "
        f"{record.plan.density_per_m2} plants/m2, N {record.plan.fertilizer_n_kg_ha}"
    )
    print(f"rules passed: {record.rule_check.passed} {record.rule_check.violations}")
    print(f"expert approved: {record.expert.approved} {record.expert.concerns}")
    if record.simulation:
        print(f"stub median yield: {record.simulation.median} kg/ha ({record.simulation.notes})")
    print(f"decision: {record.decision.action} after {record.decision.iteration} revisions. {record.decision.reason}")
    folder = ROOT / "outputs" / "runs"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    path = folder / f"{args.year}_{stamp}.json"
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    print(f"saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
