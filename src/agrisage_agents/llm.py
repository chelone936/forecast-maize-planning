"""LLM calls. FakeLLMClient runs the loop with no network. No vendor is chosen yet."""

import json


class LLMClient:
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError


class FakeLLMClient(LLMClient):
    """Canned JSON so the coordinator can run offline."""

    def __init__(self, expert_approved: bool = True, revise_density: bool = False):
        self.expert_approved = expert_approved
        self.revise_density = revise_density
        self._plans = 0

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if "ClimateBrief" in system_prompt:
            return json.dumps({
                "summary": "Short rains are uncertain. This is a demo reading, not a real forecast.",
                "key_numbers": {"chance_dry": 0.3, "chance_normal": 0.4, "chance_wet": 0.3},
                "confidence": "low",
            })
        if "ExpertReview" in system_prompt:
            return json.dumps({
                "approved": self.expert_approved,
                "concerns": [] if self.expert_approved else ["Demo rejection so the loop keeps revising."],
                "suggestions": [] if self.expert_approved else ["Try an earlier sowing date."],
            })
        self._plans += 1
        too_dense = self.revise_density and self._plans == 1
        return json.dumps({
            "variety": "Katumani",
            "sowing_date": "2015-11-01",
            "density_per_m2": 6.0 if too_dense else 4.0,
            "fertilizer_n_kg_ha": 0,
            "rationale": "First try at 6 plants/m2." if too_dense else "Revised to 4.0 plants/m2, under the 4.5 cap.",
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
