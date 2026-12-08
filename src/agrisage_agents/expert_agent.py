"""Local expert reads the plan against the notes."""

from pathlib import Path

from agrisage_data.site import ROOT
from agrisage_agents.llm import ask
from agrisage_agents.schemas import ClimateBrief, ExpertReview, Plan

PROMPT = Path(__file__).parent / "prompts" / "expert.md"


def run(
    plan: Plan,
    brief: ClimateBrief,
    llm,
    messages: list,
    *,
    simulation=None,
    ref_p10: float | None = None,
) -> ExpertReview:
    from agrisage_agents.schemas import SimulationResult

    notes = (ROOT / "config" / "expert_notes.md").read_text(encoding="utf-8")
    lines = [
        "Plan:",
        plan.model_dump_json(),
        "",
        "Climate brief:",
        brief.model_dump_json(),
    ]
    if isinstance(simulation, SimulationResult):
        lines.extend([
            "",
            "APSIM over SEAS5 members (this plan):",
            f"  median {simulation.median:.0f} kg/ha, p10 {simulation.p10:.0f}, p90 {simulation.p90:.0f}",
        ])
        if ref_p10 is not None:
            lines.append(f"  fixed reference p10 {ref_p10:.0f} kg/ha")
    lines.extend(["", "Expert notes:", notes])
    user = "\n".join(lines)
    reply = ask(llm, PROMPT.read_text(encoding="utf-8"), user, messages)
    return ExpertReview.model_validate_json(reply)
