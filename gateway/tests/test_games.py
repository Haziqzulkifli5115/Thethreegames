"""Forwarding to games, one result per finished game, one board per game, no page-sent scores."""
import json

import httpx
import pytest

import games
from conftest import GOOD_PASSWORD

MATCH = "a" * 32
MATCH2 = "b" * 32


def sign_up(client, email, username):
    r = client.post("/auth/register", json={"email": email, "username": username, "password": GOOD_PASSWORD, "password_again": GOOD_PASSWORD})
    assert r.status_code == 201
    return r.json()


@pytest.fixture
def fake_services(monkeypatch):
    """Stand-in game services. `replies[(game, path)]` is the JSON they send back."""
    seen = []
    replies = {}

    def handler(request: httpx.Request):
        game = {v["url"]: k for k, v in games.GAMES.items()}.get(str(request.url).split("/", 3)[0] + "//" + request.url.netloc.decode())
        seen.append({"game": game, "path": request.url.path, "headers": dict(request.headers), "body": request.content})
        if request.headers.get("x-internal-secret") != "test-internal-secret":
            return httpx.Response(403, json={"error": "no"})
        body = replies.get((game, request.url.path), {"id": MATCH, "status": "playing", "result": None})
        if body == "stream":
            lines = [{"type": "token", "text": "Hello"}, {"type": "game", "game": {"id": MATCH2, "status": "won", "result": {"outcome": "won", "points": 1, "effort": 4}}}]
            return httpx.Response(200, content="".join(json.dumps(x) + "\n" for x in lines), headers={"content-type": "application/x-ndjson"})
        return httpx.Response(200, json=body)

    urls = {"mystery": "http://mystery.test", "kitchen": "http://kitchen.test", "quiz": "http://quiz.test"}
    for name, url in urls.items():
        monkeypatch.setitem(games.GAMES[name], "url", url)
    real = httpx.AsyncClient
    monkeypatch.setattr(games.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return seen, replies


def test_signed_out_game_call_is_refused(client, fake_services):
    assert client.post("/games/quiz/games", json={"topic": "Space"}).status_code == 401
    assert fake_services[0] == []


def test_forward_passes_player_id_and_secret(client, fake_services):
    me = sign_up(client, "a@example.com", "alpha")
    r = client.post("/games/quiz/games", json={"topic": "Space"})
    assert r.status_code == 200
    call = fake_services[0][-1]
    assert call["path"] == "/games"
    assert call["headers"]["x-player-id"] == me["game_id"]
    assert call["headers"]["x-request-id"].startswith("req_")
    assert "test-internal-secret" not in r.text


def test_unknown_paths_are_not_forwarded(client, fake_services):
    sign_up(client, "a@example.com", "alpha")
    assert client.post("/games/quiz/games/../../admin").status_code == 404
    assert client.get("/games/quiz/results").status_code == 404
    assert client.post("/games/chess/games").status_code == 404
    for game in ("mystery", "kitchen", "quiz"):
        assert client.get(f"/games/{game}/internal/calls/abcdef0123456789").status_code == 404  # report-only endpoint
    assert fake_services[0] == []


def test_finished_game_counts_once_and_only_on_its_board(client, fake_services):
    seen, replies = fake_services
    sign_up(client, "a@example.com", "alpha")
    replies[("quiz", f"/games/{MATCH}")] = {"id": MATCH, "status": "finished", "result": {"outcome": "finished", "points": 40, "effort": 5}}
    for _ in range(3):
        client.get(f"/games/quiz/games/{MATCH}")
    quiz = client.get("/leaderboard/quiz").json()
    assert quiz["top"] == [{"rank": 1, "username": "alpha", "game_id": quiz["top"][0]["game_id"], "points": 40, "effort": 5, "games": 1}]
    assert quiz["me"]["rank"] == 1
    assert client.get("/leaderboard/mystery").json()["top"] == []
    assert client.get("/leaderboard/kitchen").json()["top"] == []
    assert "@" not in json.dumps(quiz)


def test_streamed_mystery_result_is_recorded(client, fake_services):
    seen, replies = fake_services
    sign_up(client, "a@example.com", "alpha")
    replies[("mystery", f"/games/{MATCH2}/confirm")] = "stream"
    r = client.post(f"/games/mystery/games/{MATCH2}/confirm", json={"yes": True, "stream": True})
    assert r.status_code == 200
    assert r.text.count("\n") == 2
    board = client.get("/leaderboard/mystery").json()
    assert board["top"][0]["points"] == 1 and board["top"][0]["effort"] == 4


def test_page_cannot_post_a_score(client, fake_services):
    sign_up(client, "a@example.com", "alpha")
    assert client.post("/leaderboard/quiz", json={"points": 9999}).status_code == 405
    assert client.post(f"/games/quiz/games/{MATCH}/result", json={"points": 9999}).status_code == 404
    assert client.get("/leaderboard/quiz").json()["top"] == []


def test_mystery_ranking_rule(client, fake_services):
    seen, replies = fake_services
    sign_up(client, "a@example.com", "alpha")
    replies[("mystery", f"/games/{MATCH}")] = {"id": MATCH, "result": {"outcome": "won", "points": 1, "effort": 9}}
    client.get(f"/games/mystery/games/{MATCH}")
    client.post("/auth/logout")
    sign_up(client, "b@example.com", "bravo")
    replies[("mystery", f"/games/{MATCH2}")] = {"id": MATCH2, "result": {"outcome": "won", "points": 1, "effort": 3}}
    client.get(f"/games/mystery/games/{MATCH2}")
    games.board_cache.clear()
    top = client.get("/leaderboard/mystery").json()["top"]
    assert [row["username"] for row in top] == ["bravo", "alpha"]


def test_delete_account_removes_player_from_boards(client, fake_services):
    seen, replies = fake_services
    sign_up(client, "a@example.com", "alpha")
    replies[("kitchen", f"/orders/{MATCH}")] = {"id": MATCH, "result": {"outcome": "served", "points": 10, "effort": 0}}
    client.get(f"/games/kitchen/orders/{MATCH}")
    assert client.post("/me/delete", json={"password": GOOD_PASSWORD}).status_code == 200
    sign_up(client, "b@example.com", "bravo")
    assert client.get("/leaderboard/kitchen").json()["top"] == []


def test_stats_and_badges(client, fake_services):
    seen, replies = fake_services
    sign_up(client, "a@example.com", "alpha")
    replies[("kitchen", f"/orders/{MATCH}")] = {"id": MATCH, "result": {"outcome": "served", "points": 10, "effort": 0}}
    client.get(f"/games/kitchen/orders/{MATCH}")
    stats = client.get("/me/stats").json()
    earned = {b["id"] for b in stats["badges"] if b["earned"]}
    assert earned == {"first_plate", "chefs_kiss", "first_try"}
    assert stats["games"]["kitchen"]["finished"] == 1


def test_game_down_is_a_friendly_503(client, monkeypatch):
    monkeypatch.setitem(games.GAMES["quiz"], "url", "http://127.0.0.1:1")
    sign_up(client, "a@example.com", "alpha")
    r = client.get("/games/quiz/topics")
    assert r.status_code == 503
    assert "resting" in r.json()["error"]["message"]
