"""One planning loop. Canned replies are the default. --llm gemini uses GEMINI_API_KEY."""

import argparse
import os
import sys
import time

os.environ.setdefault("AGRISAGE_APSIM_WORKERS", "1")
from datetime import datetime
from pathlib import Path

from agrisage_agents.coordinator import coordinate
from agrisage_agents.data_access import get_season_context
from agrisage_agents.llm import ClaudeLLMClient, FakeLLMClient, OllamaLLMClient, RealLLMClient, pick_qwen_model
from agrisage_agents.provenance import run_provenance
from agrisage_agents.schemas import ForecastSummary, RunRecord, SeasonContext
from agrisage_agents.p10_check import member_weather_paths
from agrisage_data.site import ROOT


def _make_llm(name: str, repeat: int):
    seed = repeat
    if name == "gemini":
        return RealLLMClient(seed=seed)
    if name == "qwen":
        import shutil
        import subprocess

        ollama = shutil.which("ollama")
        if not ollama:
            raise RuntimeError("Ollama was not found on PATH. Install Ollama and pull a Qwen model for --llm qwen.")
        listed = subprocess.run([ollama, "list"], capture_output=True, text=True, check=False)
        model = pick_qwen_model(listed.stdout or "")
        return OllamaLLMClient(model, seed=seed)
    if name == "claude":
        return ClaudeLLMClient()
    return FakeLLMClient(seed=seed)


def load_context(year: int) -> SeasonContext:
    try:
        return get_season_context(year)
    except FileNotFoundError:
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
    parser.add_argument("--llm", choices=["canned", "gemini", "qwen", "claude"], default="canned")
    parser.add_argument("--simulator", choices=["apsim", "stub"], default="apsim")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat index 1–3; used as LLM seed when supported")
    parser.add_argument("--out", default="", help="Optional output path for the run JSON")
    args = parser.parse_args(argv)
    try:
        llm = _make_llm(args.llm, args.repeat)
        context = load_context(args.year)
        if args.simulator == "stub":
            weather = []
        else:
            weather = [str(p) for p in member_weather_paths(args.year)]
        started = time.perf_counter()
        record = coordinate(context, llm, simulator_mode=args.simulator, weather_files=weather)
        elapsed = time.perf_counter() - started
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    prov = run_provenance(args.year)
    record.model_name = llm.model_name or args.llm
    record.generation_settings = llm.generation_settings()
    record.repeat = args.repeat
    record.elapsed_seconds = round(elapsed, 3)
    record.soil_scenario = prov["soil_scenario"]
    record.git_commit = prov["git_commit"]
    record.input_hashes = prov["input_hashes"]
    record.apsim_version = prov["apsim_version"]
    folder = ROOT / "outputs" / "runs"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    path = Path(args.out) if args.out else folder / f"{args.year}_{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    print_demo(record, path)
    return 0


def print_demo(record: RunRecord, path) -> None:
    print(f"LLM: {record.model_name or 'canned'}")
    source = record.context.forecast.source
    if source == "demo":
        print(f"Forecast: demo (no data/processed/forecasts/seas5_{record.context.year}.json)")
    else:
        print(f"Forecast: {source}")
    print()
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
        kind = "stub" if record.simulation.notes.startswith("Stub") else "apsim"
        print(f"  Simulator: {kind}")
        print(f"  Median {record.simulation.median:.0f} kg/ha. {record.simulation.notes}")
    print()
    print("Decision")
    print(f"  {record.decision.action.capitalize()}. {record.decision.reason}")
    print(f"  Outcome: {record.outcome}")
    print()
    plan = record.plan
    print(
        f"Locked {plan.variety} at {plan.density_per_m2} plants/m2, sown {plan.sowing_date}, "
        f"after {record.decision.iteration} revision(s). Saved {path.name}."
    )


if __name__ == "__main__":
    sys.exit(main())