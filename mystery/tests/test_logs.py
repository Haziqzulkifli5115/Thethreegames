"""Structured logs in a game service: the gateway's request ID and the Game ID on every line."""
import io
import json
import logging

import pytest

import case
from test_mystery import SOLUTION, start

RID = "req_0123456789abcdef"


@pytest.fixture
def lines():
    import logs
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logs.JsonFormatter())
    logging.getLogger("arcade").addHandler(handler)
    yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    logging.getLogger("arcade").removeHandler(handler)


def test_one_click_shares_the_request_id(client, headers, lines):
    game_id = start(client, headers)
    client.post(f"/games/{game_id}/ask", json={"suspect": "s1", "question": "Where were you?"}, headers={**headers(), "x-request-id": RID})
    mine = [r for r in lines() if r.get("request_id") == RID]
    events = {r["event"] for r in mine}
    assert {"request", "model_call"} <= events
    for row in mine:
        assert row["service"] == "mystery" and row["game"] == "mystery"
        assert row["player_id"] == "TQ-PLAYER01"
        assert row["game_id"] == game_id
    call = next(r for r in mine if r["event"] == "model_call")
    assert {"step", "model", "input_tokens", "output_tokens", "latency_ms", "cost_usd", "outcome"} <= call.keys()


def test_secret_answer_never_logged(client, headers, lines):
    game_id = start(client, headers)
    client.post(f"/games/{game_id}/accuse", json={"suspect": SOLUTION["killer"], "weapon": SOLUTION["weapon"]}, headers=headers())
    client.post(f"/games/{game_id}/confirm", json={"confirm": True}, headers=headers())
    for row in lines():
        assert not ({"killer", "solution", "weapon_answer"} & row.keys())


def test_rejected_input_is_a_warning(client, headers, lines):
    game_id = start(client, headers)
    client.post(f"/games/{game_id}/ask", json={"suspect": "s1", "question": "x" * 500}, headers=headers())
    client.post("/games", json={}, headers={"x-internal-secret": "wrong", "x-player-id": "TQ-X"})
    rows = lines()
    assert any(r["level"] == "WARNING" and r.get("status") in (403, 422) for r in rows)


def test_model_tokens_are_reported_to_the_gateway_once(client, headers):
    game_id = start(client, headers)
    asked = client.post(f"/games/{game_id}/ask", json={"suspect": "s1", "question": "Where were you?"}, headers=headers())
    assert int(asked.headers["x-tokens-used"]) > 0
    again = client.get(f"/games/{game_id}", headers=headers())
    assert again.headers["x-tokens-used"] == "0"
