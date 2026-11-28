"""LLM calls. FakeLLMClient runs the loop with no network. No vendor is chosen yet."""

import json


class LLMClient:
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError


class FakeLLMClient(LLMClient):
    """Canned JSON so the coordinator can run offline."""

    def __init__(self, expert_approved: bool = True):
        self.expert_approved = expert_approved

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if "ClimateBrief" in system_prompt:
            return json.dumps({
                "summary": "Demo brief for the meeting. This is not a real forecast reading.",
                "key_numbers": {"note": "demo"},
                "confidence": "low",
            })
        if "ExpertReview" in system_prompt:
            return json.dumps({
                "approved": self.expert_approved,
                "concerns": [] if self.expert_approved else ["Demo rejection so the loop keeps revising."],
                "suggestions": [] if self.expert_approved else ["Try an earlier sowing date."],
            })
        return json.dumps({
            "variety": "Katumani",
            "sowing_date": "2015-11-01",
            "density_per_m2": 4.0,
            "fertilizer_n_kg_ha": 0,
            "rationale": "Demo plan. Density stays at or under 4.5 plants/m2.",
        })


class RealLLMClient(LLMClient):
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        # TODO: connect a model provider. No vendor is selected.
        raise NotImplementedError("TODO: connect a model provider. No vendor is selected.")


def ask(llm: LLMClient, system_prompt: str, user_prompt: str, messages: list) -> str:
    messages.append({"role": "user", "content": user_prompt})
    reply = llm.complete(system_prompt, user_prompt)
    messages.append({"role": "assistant", "content": reply})
    return reply
