"""The arcade is model agnostic: the provider and model come only from settings, never from code."""
import re
from pathlib import Path

import pytest

import arcade

ROOT = Path(__file__).resolve().parents[1]
GAME_MODEL_CODE = ["mystery/llm.py", "kitchen/llm.py", "quiz/llm.py", "shared/simple_llm.py"]


def choose(monkeypatch, provider, model, key="key-123", base=""):
    for name in ("OPENAI_MODEL", "OPENAI_API_KEY", "OPENAI_BASE_URL"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv("LLM_API_KEY", key)
    monkeypatch.setenv("LLM_BASE_URL", base)


@pytest.mark.parametrize("provider, model, model_id, langchain", [
    ("openai", "gpt-6-luna", "openai/gpt-6-luna", "openai"),
    ("anthropic", "claude-test", "anthropic/claude-test", "anthropic"),
    ("gemini", "gemini-test", "gemini/gemini-test", "google_genai"),
    ("mistral", "mistral-test", "mistral/mistral-test", "mistralai"),
    ("groq", "llama-test", "groq/llama-test", "groq"),
    ("openrouter", "some/model", "openrouter/some/model", "openrouter"),
])
def test_any_provider_is_chosen_from_settings(monkeypatch, provider, model, model_id, langchain):
    choose(monkeypatch, provider, model)
    assert arcade.model_id() == model_id
    assert arcade.langchain_provider() == langchain
    assert not arcade.is_fake()


def test_model_name_that_already_has_the_provider_is_not_doubled(monkeypatch):
    choose(monkeypatch, "anthropic", "anthropic/claude-test")
    assert arcade.model_id() == "anthropic/claude-test"


def test_key_is_handed_to_the_providers_own_variable(monkeypatch):
    choose(monkeypatch, "anthropic", "claude-test", key="sk-ant-123")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    arcade.export_provider_key()
    import os
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-ant-123"


def test_ollama_needs_no_key(monkeypatch):
    choose(monkeypatch, "ollama", "llama-test", key="")
    assert arcade.model_id() == "ollama/llama-test"


def test_reasoning_effort_is_only_sent_to_openai(monkeypatch):
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")
    choose(monkeypatch, "openai", "gpt-6-luna")
    assert arcade.uses_reasoning_effort()
    choose(monkeypatch, "anthropic", "claude-test")
    assert not arcade.uses_reasoning_effort()


def test_real_provider_needs_a_model_name(monkeypatch):
    choose(monkeypatch, "anthropic", "")
    with pytest.raises(RuntimeError, match="LLM_MODEL"):
        arcade.llm_settings()


@pytest.mark.parametrize("path", GAME_MODEL_CODE)
def test_no_game_hard_codes_a_provider(path):
    code = (ROOT / path).read_text(encoding="utf-8")
    assert "ChatOpenAI" not in code
    assert "from openai import" not in code
    assert not re.search(r"""["']openai/""", code)
