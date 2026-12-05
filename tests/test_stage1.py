import json

import pytest

import recorder
from arcade import database_url, is_fake, llm_settings, prices, setting
from fake_model import FAKE_ANSWERS
from simple_llm import ask


def test_missing_setting_stops_with_its_name(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        setting("JWT_SECRET")


def test_real_provider_needs_a_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        llm_settings()


def test_older_openai_names_still_work(monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "PRICE_INPUT_PER_M", "PRICE_OUTPUT_PER_M"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_M", "0.10")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_M", "0.50")
    values = llm_settings()
    assert values["LLM_PROVIDER"] == "openai" and values["LLM_MODEL"] == "gpt-test" and values["LLM_API_KEY"] == "sk-test-123"
    assert prices() == (0.10, 0.50)


def test_no_key_means_practice_model(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    assert is_fake()


def test_database_url_is_built_from_db_settings(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for name, value in {"DB_HOST": "localhost", "DB_PORT": "5432", "DB_NAME": "threegames", "DB_USER": "postgres", "DB_PASSWORD": "p@ss:w/rd"}.items():
        monkeypatch.setenv(name, value)
    assert database_url() == "postgresql+psycopg://postgres:p%40ss%3Aw%2Frd@localhost:5432/threegames"
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")
    assert database_url() == "sqlite:///x.db"


def test_fake_model_answers_and_is_recorded(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    recorder.clear()
    assert is_fake()
    for game in ("mystery", "kitchen", "quiz"):
        assert ask(game, None, "You are a test.", "Hello")
    assert len(recorder.CALLS) == 3
    assert {row["model"] for row in recorder.CALLS} == {"fake"}


def test_fake_kitchen_and_quiz_answers_are_valid_json():
    for step, text in FAKE_ANSWERS["kitchen"].items():
        assert isinstance(json.loads(text), dict), step
    question = json.loads(FAKE_ANSWERS["quiz"]["question"])
    assert len(question["options"]) == 4
    assert 0 <= question["correct"] <= 3


def test_settings_can_come_from_a_secret_file(tmp_path, monkeypatch):
    import arcade

    secret = tmp_path / "jwt_secret"
    secret.write_text("from-a-file-0123456789\n", encoding="utf-8")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("JWT_SECRET_FILE", str(secret))
    assert arcade.setting("JWT_SECRET") == "from-a-file-0123456789"
    monkeypatch.setenv("JWT_SECRET", "from-the-environment")
    assert arcade.setting("JWT_SECRET") == "from-the-environment"
