"""Local expert reads the plan against the notes."""

from pathlib import Path

from agrisage_data.site import ROOT
from agrisage_agents.llm import ask
from agrisage_agents.schemas import ClimateBrief, ExpertReview, Plan

PROMPT = Path(__file__).parent / "prompts" / "expert.md"


def run(plan: Plan, brief: ClimateBrief, llm, messages: list) -> ExpertReview:
    notes = (ROOT / "config" / "expert_notes.md").read_text(encoding="utf-8")
    user = "\n".join([
        "Plan:",
        plan.model_dump_json(),
        "",
        "Climate brief:",
        brief.model_dump_json(),
        "",
        "Expert notes:",
        notes,
    ])
    reply = ask(llm, PROMPT.read_text(encoding="utf-8"), user, messages)
    return ExpertReview.model_validate_json(reply)
