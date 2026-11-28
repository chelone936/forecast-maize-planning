"""Turn a climate brief into one plan. Choices stay inside options.csv."""

from pathlib import Path

from agrisage_agents.llm import ask
from agrisage_agents.rule_check import options_text
from agrisage_agents.schemas import ClimateBrief, Plan

PROMPT = Path(__file__).parent / "prompts" / "planner.md"


def run(brief: ClimateBrief, llm, messages: list, feedback: str = "") -> Plan:
    user = "\n".join([
        "Climate brief:",
        brief.model_dump_json(),
        "",
        "Allowed options:",
        options_text(),
        "",
        "Feedback from the last check:",
        feedback or "None.",
    ])
    reply = ask(llm, PROMPT.read_text(encoding="utf-8"), user, messages)
    return Plan.model_validate_json(reply)
