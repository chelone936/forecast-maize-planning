"""LLM calls. FakeLLMClient runs the loop with no network.

RealLLMClient calls Gemini. The key is GEMINI_API_KEY from the environment or from .env.
Qwen and Claude can be added later as other LLMClient classes. They are not here.
"""

import json
import os
import urllib.error
import urllib.request

from agrisage_data.site import ROOT


DEFAULT_TEMPERATURE = 0.2


class LLMClient:
    model_name = ""
    last_raw = ""
    temperature = DEFAULT_TEMPERATURE
    provider = ""
    seed: int | None = None
    seed_honoured: bool = False

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError

    def generation_settings(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model_name,
            "temperature": self.temperature,
            "seed": self.seed,
            "seed_honoured": self.seed_honoured,
        }


class ClaudeLLMClient(LLMClient):
    provider = "claude"

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        del system_prompt, user_prompt
        raise NotImplementedError("Claude API not configured yet")


class FakeLLMClient(LLMClient):
    """Canned JSON in the same shape as the prompt files. No network."""
    provider = "canned"

    def __init__(self, expert_approved: bool = True, revise_density: bool = False, seed: int | None = None):
        self.expert_approved = expert_approved
        self.revise_density = revise_density
        self.seed = seed
        self.seed_honoured = False
        # Default demo: the expert rejects the first plan, then the planner revises.
        # The density-6 demo skips that, because the rule check already sends it back.
        self.expert_rejects_once = expert_approved and not revise_density
        self._plans = 0
        self._reviews = 0

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        del user_prompt
        self.model_name = "canned"
        if "ExpertReview" in system_prompt:
            return self._remember(self._review())
        if "climate analyst" in system_prompt:
            return self._remember(self._brief())
        return self._remember(self._next_plan())

    def _remember(self, reply: str) -> str:
        self.last_raw = reply
        return reply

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
            return self._plan(6.0, 0, "Katumani", "2015-11-01", "First plan. Density is above the 4.5 cap.", "None. This is the first plan.")
        if self.revise_density:
            return self._plan(4.22, 0, "Katumani", "2015-11-01", "Revised to 4.22 plants/m2 from the allowed list.", "Lowered density from 6.0 to 4.22 so the rule check can pass.")
        if self._plans == 1:
            return self._plan(
                4.22,
                120,
                "Katumani",
                "2015-10-15",
                "First plan uses the highest allowed density and nitrogen, as if the season were wet.",
                "None. This is the first plan.",
            )
        return self._plan(
            2.18,
            0,
            "Katumani",
            "2015-11-15",
            "Revised to 2.18 plants/m2 after the expert said 4.22 with 120 kg N was too risky for a dry outlook.",
            "Cut density from 4.22 to 2.18 and nitrogen from 120 to 0.",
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


def choose_flash_model(models: list[dict]) -> str:
    """Pick a flash model from the list the key can see. No name is hard-coded."""
    names = []
    for model in models:
        name = str(model.get("name") or "")
        methods = model.get("supportedGenerationMethods") or []
        if methods and "generateContent" not in methods:
            continue
        if "flash" in name.lower():
            names.append(name)
    if not names:
        available = [str(model.get("name") or "") for model in models]
        raise RuntimeError(f"No Gemini flash model is available to this key. Models: {available}")

    def rank(name: str) -> tuple:
        low = name.lower()
        return ("lite" in low, "preview" in low, "exp" in low, len(name), name)

    return sorted(names, key=rank)[0]


def _redact(text: str, api_key: str) -> str:
    if api_key:
        text = text.replace(api_key, "REDACTED")
    return text[:500]


def _retryable(status: int, body: str) -> bool:
    low = body.lower()
    return status in {429, 500, 503} or "resource_exhausted" in low or "quota" in low or "rate limit" in low


def _limit_message(status: int, body: str, api_key: str) -> str:
    detail = _redact(body, api_key)
    if status == 429 or "quota" in body.lower() or "resource_exhausted" in body.lower() or "rate" in body.lower():
        return (
            "Gemini refused the call because of a rate limit or the free-tier quota. "
            f"Retried 3 times. HTTP {status}. {detail}"
        )
    return f"Gemini HTTP {status}. {detail}"


def urllib_transport(method: str, url: str, headers: dict, body: bytes | None = None) -> tuple[int, str]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def _dotenv_paths():
    return (ROOT / ".env", ROOT / "config" / ".env")


def _key_in_env_file(path) -> str:
    if not path.is_file():
        return ""
    # ponytail: one KEY=value scan, python-dotenv if this file grows past a single key
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        name, value = text.split("=", 1)
        if name.strip() == "GEMINI_API_KEY":
            return value.strip().strip('"').strip("'")
    return ""


def gemini_api_key() -> str:
    """GEMINI_API_KEY from the environment, or the same name in .env."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    for path in _dotenv_paths():
        found = _key_in_env_file(path)
        if found:
            return found
    return ""


class OllamaLLMClient(LLMClient):
    """Local Qwen (or other) via Ollama chat API with JSON format."""

    provider = "qwen"

    def __init__(self, model: str, transport=None, host: str = "http://127.0.0.1:11434", seed: int | None = None):
        self.model_name = model
        self.host = host.rstrip("/")
        self.transport = transport or urllib_transport
        self.last_raw = ""
        self.seed = seed
        self.seed_honoured = False

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.host}/api/chat"
        options = {"temperature": self.temperature}
        if self.seed is not None:
            options["seed"] = self.seed
        payload = {
            "model": self.model_name,
            "stream": False,
            "format": "json",
            "options": options,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            body = self._post(url, payload)
        except RuntimeError as exc:
            if self.seed is not None and ("seed" in str(exc).lower() or "unknown" in str(exc).lower()):
                options.pop("seed", None)
                payload["options"] = options
                body = self._post(url, payload)
                self.seed_honoured = False
            else:
                raise
        else:
            self.seed_honoured = self.seed is not None
        self.last_raw = body
        parsed = json.loads(body)
        return parsed["message"]["content"]

    def _post(self, url: str, payload: dict) -> str:
        status, body = self.transport("POST", url, {"Content-Type": "application/json"}, json.dumps(payload).encode("utf-8"))
        if status != 200:
            raise RuntimeError(f"Ollama HTTP {status}. {body[:500]}")
        return body


def pick_qwen_model(models_text: str) -> str:
    for line in models_text.splitlines():
        name = line.strip()
        if name and "qwen" in name.lower():
            return name.split()[0]
    raise RuntimeError("No Qwen model found. Run: ollama pull qwen2.5:3b")


class RealLLMClient(LLMClient):
    """Gemini. The model is chosen by listing the models the key can use."""
    provider = "gemini"

    def __init__(
        self,
        api_key: str | None = None,
        transport=None,
        sleep=None,
        temperature: float = DEFAULT_TEMPERATURE,
        seed: int | None = None,
    ):
        if api_key is None:
            api_key = gemini_api_key()
        self.api_key = api_key or ""
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not set. The Gemini client was not called.")
        self.transport = transport or urllib_transport
        self.sleep = sleep or _sleep
        self.temperature = temperature
        self.seed = seed
        self.seed_honoured = False
        self.model_name = ""
        self.last_raw = ""

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if not self.model_name:
            self.model_name = choose_flash_model(self._list_models())
        url = f"https://generativelanguage.googleapis.com/v1beta/{self.model_name}:generateContent"
        generation_config = {"temperature": self.temperature, "responseMimeType": "application/json"}
        if self.seed is not None:
            generation_config["seed"] = self.seed
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        try:
            body = self._call("POST", url, payload)
            self.seed_honoured = self.seed is not None
        except RuntimeError as exc:
            text = str(exc).lower()
            if self.seed is not None and ("seed" in text or "invalid" in text or "unknown field" in text):
                generation_config.pop("seed", None)
                payload["generationConfig"] = generation_config
                body = self._call("POST", url, payload)
                self.seed_honoured = False
            else:
                raise
        self.last_raw = body
        try:
            parsed = json.loads(body)
            return parsed["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Gemini reply could not be read. {_redact(body, self.api_key)}") from exc

    def _list_models(self) -> list[dict]:
        models = []
        page = ""
        for _ in range(5):
            url = "https://generativelanguage.googleapis.com/v1beta/models"
            if page:
                url = f"{url}?pageToken={page}"
            body = self._call("GET", url, None)
            parsed = json.loads(body)
            models.extend(parsed.get("models") or [])
            page = parsed.get("nextPageToken") or ""
            if not page:
                break
        return models

    def _call(self, method: str, url: str, payload: dict | None) -> str:
        headers = {"x-goog-api-key": self.api_key}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        delay = 1
        last_status = 0
        last_body = ""
        for attempt in range(4):
            status, body = self.transport(method, url, headers, data)
            self.last_raw = body
            if status == 200:
                return body
            last_status, last_body = status, body
            if not _retryable(status, body) or attempt == 3:
                break
            self.sleep(delay)
            delay *= 2
        raise RuntimeError(_limit_message(last_status, last_body, self.api_key))


def _sleep(seconds: float) -> None:
    import time

    time.sleep(seconds)


def ask(llm: LLMClient, system_prompt: str, user_prompt: str, messages: list) -> str:
    messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    reply = llm.complete(system_prompt, user_prompt)
    messages.append({
        "role": "assistant",
        "content": reply,
        "raw": getattr(llm, "last_raw", reply),
        "model": getattr(llm, "model_name", ""),
    })
    return reply
