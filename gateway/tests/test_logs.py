"""Structured logs (brief 9.3): one JSON object per line, one request ID per click, no secrets."""
import io
import json
import logging

import pytest

import logs
from conftest import GOOD_PASSWORD
from test_games import fake_services, sign_up  # noqa: F401  (fixture reused)

FIELDS_EVERY_LINE = {"time", "service", "level", "message"}


@pytest.fixture
def lines():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logs.JsonFormatter())
    logger = logging.getLogger("arcade")
    logger.addHandler(handler)
    yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    logger.removeHandler(handler)


def test_every_line_is_json_with_the_fields(client, lines):
    client.get("/me")
    rows = lines()
    assert rows
    for row in rows:
        assert FIELDS_EVERY_LINE <= row.keys()
        assert row["service"] == "gateway"
        assert row["time"].endswith("Z")
        assert row["request_id"].startswith("req_")


def test_one_request_id_per_click_reaches_the_game(client, fake_services, lines):  # noqa: F811
    sign_up(client, "logs@example.com", "logsy")
    r = client.post("/games/quiz/games", json={"topic": "Space"})
    rid = r.headers["x-request-id"]
    sent = fake_services[0][-1]["headers"]
    access = [row for row in lines() if row.get("event") == "request" and row["path"] == "/games/quiz/games"]
    assert access and access[-1]["request_id"] == rid
    assert access[-1]["player_id"].startswith("TQ-")
    assert access[-1]["game"] == "quiz"
    assert sent["x-request-id"] == rid


def test_different_clicks_get_different_ids(client):
    a = client.get("/health").headers["x-request-id"]
    b = client.get("/health").headers["x-request-id"]
    assert a != b


def test_failed_login_logs_no_password_or_email(client, make_user, lines):
    make_user(email="secretive@example.com")
    client.post("/auth/login", json={"email": "secretive@example.com", "password": "wrong-" + GOOD_PASSWORD})
    client.post("/auth/register", json={"email": "x", "username": "y", "password": GOOD_PASSWORD})
    text = json.dumps(lines())
    assert GOOD_PASSWORD not in text
    assert "secretive" not in text
    rows = lines()
    assert any(r.get("event") == "account_refused" and r["outcome"] == "rejected" for r in rows)
    assert any(r.get("event") == "input_rejected" for r in rows)


def test_session_cookie_and_secrets_never_logged(client, lines):
    r = client.post("/auth/register", json={"email": "cookie@example.com", "username": "cookie", "password": GOOD_PASSWORD, "password_again": GOOD_PASSWORD})
    client.get("/me")
    text = json.dumps(lines())
    for value in r.cookies.values():
        assert value not in text
    assert "test-internal-secret" not in text
    assert "test-jwt-secret" not in text


def test_scrubbing_rules():
    logs._secret_values = ["a-very-secret-value"]
    try:
        assert logs.scrub("key sk-abcdefghijkl123 ok") == "key [key] ok"
        assert "[jwt]" in logs.scrub("eyJhbGciOi.eyJzdWIiOiIx.c2lnbmF0dXJl")
        assert logs.scrub("mail me at bob@example.com") == "mail me at [email]"
        assert logs.scrub("/reset#token=abc123") == "/reset#token=[hidden]"
        assert logs.scrub("x a-very-secret-value y") == "x [secret] y"
        assert logs.clean({"password": "p", "prompt": "full prompt", "killer": "s2", "step": "ask"}) == {"step": "ask"}
    finally:
        logs._secret_values = None


def test_model_call_trace_becomes_a_log_line(monkeypatch, lines):
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_M", "0.15")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_M", "0.60")
    logs.from_trace({"service": "quiz", "kind": "model_call", "trace_id": "f" * 32 + ":r2", "request_id": "req_1234abcd",
                     "player": "TQ-AB12CD34", "step": "contestant_answer", "model": "gpt-x", "input_tokens": 412,
                     "output_tokens": 96, "latency_s": 1.83, "outcome": "ok"})
    logs.from_trace({"service": "kitchen", "kind": "event", "event": "allergy_check_failed", "trace_id": "e" * 32})
    call, failed = lines()[-2:]
    assert call["game"] == "quiz" and call["game_id"] == "f" * 32 and call["round"] == "r2"
    assert call["player_id"] == "TQ-AB12CD34" and call["request_id"] == "req_1234abcd"
    assert (call["step"], call["input_tokens"], call["output_tokens"], call["latency_ms"]) == ("contestant_answer", 412, 96, 1830)
    assert call["cost_usd"] == pytest.approx(412 * 0.15e-6 + 96 * 0.60e-6)
    assert failed["level"] == "WARNING" and failed["event"] == "allergy_check_failed" and failed["outcome"] == "rejected"


def test_tokens_a_game_reports_count_against_the_daily_budget(client, fake_services, monkeypatch):  # noqa: F811
    import httpx
    import limits
    import main  # noqa: F401
    player = sign_up(client, "budget@example.com", "budgety")
    make_client = httpx.AsyncClient  # already the fake_services factory

    def client_reporting_tokens(*args, **kwargs):
        game_client = make_client(*args, **kwargs)
        real_send = game_client.send

        async def send(request, **options):
            response = await real_send(request, **options)
            response.headers["x-tokens-used"] = "1500"
            return response
        game_client.send = send
        return game_client

    monkeypatch.setattr(httpx, "AsyncClient", client_reporting_tokens)
    from db import SessionLocal, User
    with SessionLocal() as db:
        user_id = db.query(User).filter_by(game_id=player["game_id"]).one().id
    before = limits.tokens_left(user_id)
    assert client.post("/games/quiz/games", json={"topic": "Space"}).status_code < 400
    assert limits.tokens_left(user_id) == before - 1500


def test_practice_model_calls_cost_nothing(monkeypatch, lines):
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_M", "0.15")
    logs.from_trace({"service": "quiz", "kind": "model_call", "model": "fake", "step": "write_question",
                     "input_tokens": 100, "output_tokens": 50, "latency_s": 0.01, "outcome": "ok"})
    assert lines()[-1]["cost_usd"] == 0
