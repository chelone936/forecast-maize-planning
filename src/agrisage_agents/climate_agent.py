"""Forecast and pre-season observations to a short climate brief."""

from pathlib import Path

from agrisage_agents.llm import ask
from agrisage_agents.schemas import ClimateBrief, SeasonContext

PROMPT = Path(__file__).parent / "prompts" / "climate.md"


def run(context: SeasonContext, llm, messages: list) -> ClimateBrief:
    user = context.model_dump_json()
    reply = ask(llm, PROMPT.read_text(encoding="utf-8"), user, messages)
    return ClimateBrief.model_validate_json(reply)
