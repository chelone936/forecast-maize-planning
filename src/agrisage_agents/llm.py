"""LLM calls. FakeLLMClient runs the loop with no network. No vendor is chosen yet."""

import json


class LLMClient:
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError


class FakeLLMClient(LLMClient):
    """Canned JSON in the same shape as the prompt files. No network."""

    def __init__(self, expert_approved: bool = True, revise_density: bool = False):
        self.expert_approved = expert_approved
        self.revise_density = revise_density
        # Default demo: the expert rejects the first plan, then the planner revises.
        # The density-6 demo skips that, because the rule check already sends it back.
        self.expert_rejects_once = expert_approved and not revise_density
        self._plans = 0
        self._reviews = 0

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        del user_prompt
        if "ExpertReview" in system_prompt:
            return self._review()
        if "climate analyst" in system_prompt:
            return self._brief()
        return self._next_plan()

    def _brief(self) -> str:
        return json.dumps({
            "summary": (
                "The most likely short rains are normal, but only just, so confidence is medium. "
                "About 250 mm is expected from October to December, below a normal season of about 300 mm. "
                "November and December bring most of the rain, and October is usually nearly dry. "
                "A season on the dry side of normal raises the risk of water stress around flowering. "
                "No satellite observations from before 1 September were provided."
            ),
            "key_numbers": {
                "chance_dry": 0.3,
                "chance_normal": 0.4,
                "chance_wet": 0.3,
                "median_rain_mm": 250,
            },
            "season_outlook": "normal",
            "confidence": "medium",
            "crop_risks": [
                "October is usually nearly dry, so early sowing can sit in dry soil.",
                "Rain near 250 mm, rather than 300 mm, raises the chance of water stress around flowering.",
            ],
            "satellite_note": "No satellite observations dated before 1 September were provided.",
        })

    def _review(self) -> str:
        self._reviews += 1
        reject = (not self.expert_approved) or (self.expert_rejects_once and self._reviews == 1)
        if reject:
            return json.dumps({
                "approved": False,
                "concerns": [
                    "Density is too high for a dry outlook: median rain is 250 mm, under a normal 300 mm, and the wet chance is only 30%."
                ],
                "suggestions": ["Reduce density to 3.5 plants/m2 and cut nitrogen unless the outlook turns wet."],
                "risk_level": "high",
                "summary": "The plan spends fertilizer and plants on a season that may not have the water to use them.",
            })
        return json.dumps({
            "approved": True,
            "concerns": [],
            "suggestions": [],
            "risk_level": "low",
            "summary": "Density and fertilizer now match a season that is not clearly wet.",
        })

    def _next_plan(self) -> str:
        self._plans += 1
        if self.revise_density and self._plans == 1:
            return self._plan(6.0, 40, "Later variety", "2015-10-05", "First plan. Density is above the 4.5 cap.", "None. This is the first plan.")
        if self.revise_density:
            return self._plan(4.0, 0, "Katumani", "2015-11-01", "Revised to 4.0 plants/m2, under the 4.5 cap.", "Lowered density from 6.0 to 4.0 so the rule check can pass.")
        if self._plans == 1:
            return self._plan(4.4, 60, "Later variety", "2015-10-05", "First plan uses a high density, as if the season were wet.", "None. This is the first plan.")
        return self._plan(
            3.5,
            0,
            "Katumani",
            "2015-11-01",
            "Revised to 3.5 plants/m2 after the expert said 4.4 was too high for a dry outlook.",
            "Switched to Katumani, moved sowing to November, cut density from 4.4 to 3.5, and set nitrogen to 0.",
        )

    def _plan(self, density: float, nitrogen: float, variety: str, sowing: str, density_why: str, changes: str) -> str:
        return json.dumps({
            "variety": variety,
            "sowing_date": sowing,
            "density_per_m2": density,
            "fertilizer_n_kg_ha": nitrogen,
            "rationale": {
                "variety": f"{variety} is chosen from the season outlook in the climate brief.",
                "sowing_date": f"Sowing on {sowing} aims at flowering in November and December.",
                "density": density_why,
                "fertilizer": f"{nitrogen} kg N/ha. Nitrogen stays low unless the season is clearly wet.",
            },
            "changes_from_previous": changes,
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
