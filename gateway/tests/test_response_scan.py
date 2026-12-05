"""Section 4.4: scan every response the gateway sends for things it must never return.

The test plays a full account life (sign up, wrong password, forgot, reset, change
password, games, leaderboards, delete) for two players, keeps every response, then
checks bodies and headers for passwords, hashes, tokens, secrets, emails and stack traces.
"""
import hashlib
import os

import httpx
import pytest

import games
from conftest import GOOD_PASSWORD

MATCH = "c" * 32
A = {"email": "alice.scan@example.com", "username": "alice_scan", "password": "Alice-Snowy-Manor-77"}
B = {"email": "bob.scan@example.com", "username": "bob_scan", "password": "Bob-Fridge-Wars-2026"}
NEW_PASSWORD = "Alice-New-Password-88"


class Recorder:
    def __init__(self, client):
        self.client = client
        self.seen = []

    def __getattr__(self, method):
        call = getattr(self.client, method)

        def wrapped(*args, **kwargs):
            response = call(*args, **kwargs)
            self.seen.append((f"{method.upper()} {args[0]}", response))
            return response
        return wrapped


@pytest.fixture
def fake_games(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"id": MATCH, "status": "finished", "result": {"outcome": "finished", "points": 30, "effort": 5}})
    for name in games.GAMES:
        monkeypatch.setitem(games.GAMES[name], "url", f"http://{name}.test")
    real = httpx.AsyncClient
    monkeypatch.setattr(games.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def body(who, **extra):
    return {"email": who["email"], "username": who["username"], "password": who["password"], "password_again": who["password"], **extra}


def test_no_response_leaks_a_secret(client, outbox, fake_games, db):
    r = Recorder(client)
    r.post("/auth/register", json=body(A))
    r.get("/me")
    r.get("/me/stats")
    r.post("/games/quiz/games", json={"topic": "Space"})
    r.get(f"/games/quiz/games/{MATCH}")
    r.get("/games/quiz/../../etc/passwd")
    r.post("/games/quiz/games", content=b"{not json")
    for game in ("mystery", "kitchen", "quiz"):
        r.get(f"/leaderboard/{game}")
    r.post("/auth/refresh")
    r.post("/auth/logout")
    r.get("/me")

    r.post("/auth/register", json=body(B))
    r.post("/auth/register", json=body(B))  # duplicate
    r.post("/auth/register", json={**body(B), "password": "short", "password_again": "short"})
    r.post("/auth/register", json={"email": "x", "username": 1})
    r.get("/leaderboard/quiz")
    r.post("/auth/logout")

    r.post("/auth/login", json={"email": A["email"], "password": "wrong-password-123"})
    r.post("/auth/login", json={"email": "nobody@example.com", "password": A["password"]})
    r.post("/auth/forgot", json={"email": A["email"]})
    r.post("/auth/forgot", json={"email": "nobody@example.com"})
    reset_token = outbox[-1][1]
    r.post("/auth/reset", json={"token": "made-up", "password": NEW_PASSWORD, "password_again": NEW_PASSWORD})
    r.post("/auth/reset", json={"token": reset_token, "password": NEW_PASSWORD, "password_again": NEW_PASSWORD})
    r.post("/auth/reset", json={"token": reset_token, "password": NEW_PASSWORD, "password_again": NEW_PASSWORD})
    r.post("/auth/login", json={"email": A["email"], "password": NEW_PASSWORD})
    r.post("/me/password", json={"current": "wrong", "password": GOOD_PASSWORD, "password_again": GOOD_PASSWORD})
    r.post("/me/username", json={"current": NEW_PASSWORD, "username": "alice_two"})
    r.post("/me/delete", json={"password": "wrong"})
    r.post("/me/delete", json={"password": NEW_PASSWORD})
    r.get("/health")

    hashes = [row[0] for row in db.execute(__import__("sqlalchemy").text("SELECT password_hash FROM users")).all()]
    forbidden = {
        "Alice's password": A["password"],
        "Alice's new password": NEW_PASSWORD,
        "Bob's password": B["password"],
        "Alice's email": A["email"],
        "Bob's email": B["email"],
        "an Argon2 hash": "$argon2",
        "the JWT secret": os.environ["JWT_SECRET"],
        "the internal secret": os.environ["INTERNAL_SECRET"],
        "the reset token": reset_token,
        "the reset token hash": hashlib.sha256(reset_token.encode()).hexdigest(),
        "a stack trace": "Traceback (most recent call last)",
        "a Python file path": 'File "',
    }
    forbidden.update({f"stored hash {i}": h for i, h in enumerate(hashes)})

    assert len(r.seen) > 30
    problems = []
    for what, response in r.seen:
        header_text = "\n".join(f"{k}: {v}" for k, v in response.headers.items() if k.lower() != "set-cookie")
        for label, secret in forbidden.items():
            if secret and (secret in response.text or secret in header_text):
                problems.append(f"{what} -> {response.status_code} contains {label}")
        if "set-cookie" in response.headers:
            for cookie in response.headers.get_list("set-cookie"):
                low = cookie.lower()
                if "httponly" not in low or "samesite" not in low:
                    problems.append(f"{what} sets a cookie without HttpOnly or SameSite")
        if response.headers.get("cache-control") != "no-store":
            problems.append(f"{what} is missing Cache-Control: no-store")
        if any(k in response.text for k in ('"password_hash"', '"token_hash"', '"jti"')):
            problems.append(f"{what} returns an internal field")
    assert problems == [], "\n".join(problems)


def test_tokens_are_never_put_in_a_url(client, outbox):
    client.post("/auth/register", json=body(A))
    client.post("/auth/forgot", json={"email": A["email"]})
    import mailer
    link = mailer.reset_link("abc123")
    assert "?" not in link and "#token=" in link
