"""Gemini client with a stand-in transport. No call to the real API."""

import json

import pytest

from agrisage_agents.llm import ClaudeLLMClient, OllamaLLMClient, RealLLMClient, ask, choose_flash_model
from scripts.run_season import main as run_season_main


MODELS = {
    "models": [
        {"name": "models/gemini-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-preview", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-flash-lite", "supportedGenerationMethods": ["generateContent"]},
    ]
}
REPLY = {"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}]}


def test_choose_flash_skips_preview_and_lite():
    assert choose_flash_model(MODELS["models"]) == "models/gemini-2.0-flash"


def test_missing_key_names_the_variable(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("agrisage_agents.llm._dotenv_paths", lambda: (tmp_path / "missing.env",))
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        RealLLMClient()


def test_dotenv_supplies_the_key(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text('GEMINI_API_KEY="from-dotenv"\n', encoding="utf-8")
    monkeypatch.setattr("agrisage_agents.llm._dotenv_paths", lambda: (env,))
    client = RealLLMClient()
    assert client.api_key == "from-dotenv"


def test_gemini_records_the_model_and_the_raw_reply():
    seen = []

    def transport(method, url, headers, body=None):
        seen.append((method, url, headers["x-goog-api-key"]))
        assert "test-key" not in url
        if method == "GET":
            return 200, json.dumps(MODELS)
        return 200, json.dumps(REPLY)

    client = RealLLMClient(api_key="test-key", transport=transport, sleep=lambda seconds: None)
    messages = []
    reply = ask(client, "system text", "user text", messages)
    assert reply == "{\"ok\": true}"
    assert client.model_name == "models/gemini-2.0-flash"
    assert messages[0]["content"] == "system text"
    assert messages[1]["content"] == "user text"
    assert messages[2]["raw"] == json.dumps(REPLY)
    assert messages[2]["model"] == "models/gemini-2.0-flash"
    assert seen[0][0] == "GET"
    assert seen[1][0] == "POST"


def test_rate_limit_retries_three_times_then_explains():
    posts = {"n": 0}
    delays = []

    def transport(method, url, headers, body=None):
        if method == "GET":
            return 200, json.dumps(MODELS)
        posts["n"] += 1
        return 429, '{"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota exceeded"}}'

    client = RealLLMClient(api_key="test-key", transport=transport, sleep=delays.append)
    with pytest.raises(RuntimeError, match="rate limit"):
        client.complete("system", "user")
    assert posts["n"] == 4
    assert delays == [1, 2, 4]
    assert "test-key" not in str(client.last_raw)


def test_gemini_flag_does_not_call_the_api_without_a_key(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("agrisage_agents.llm._dotenv_paths", lambda: (tmp_path / "missing.env",))

    def fail(*args, **kwargs):
        raise AssertionError("the Gemini API was called")

    monkeypatch.setattr("agrisage_agents.llm.urllib_transport", fail)
    assert run_season_main(["--year", "2015", "--llm", "gemini", "--simulator", "stub"]) == 1
    assert "GEMINI_API_KEY" in capsys.readouterr().err


def test_ollama_client_uses_json_format():
    def transport(method, url, headers, body=None):
        payload = json.loads(body.decode("utf-8"))
        assert payload["format"] == "json"
        assert payload["options"]["temperature"] == 0.2
        assert payload["options"]["seed"] == 2
        return 200, json.dumps({"message": {"content": "{\"ok\": true}"}})

    client = OllamaLLMClient("qwen2.5:3b", transport=transport, seed=2)
    assert client.complete("sys", "user") == "{\"ok\": true}"
    assert client.seed_honoured is True


def test_gemini_send_seed_in_generation_config():
    calls = []

    def transport(method, url, headers, body=None):
        if body:
            calls.append(json.loads(body.decode("utf-8")))
        if "models" in url and method == "GET":
            return 200, json.dumps({"models": [{"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]}]})
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})

    client = RealLLMClient(api_key="test-key", transport=transport, seed=1)
    client.complete("sys", "user")
    assert any("generationConfig" in c and c["generationConfig"].get("seed") == 1 for c in calls if "contents" in c)
    assert client.seed_honoured is True


def test_claude_provider_raises():
    with pytest.raises(NotImplementedError, match="Claude API"):
        ClaudeLLMClient().complete("s", "u")
