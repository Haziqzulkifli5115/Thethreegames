import base64
import json
import time

import jwt
import pytest

import config
import limits
from conftest import GOOD_PASSWORD

ACCESS, REFRESH = config.ACCESS_COOKIE, config.REFRESH_COOKIE
SECRET = "test-jwt-secret-that-is-long-enough-0123456789"


def b64(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def sign_up(client, email="haziq@example.com", username="haziq"):
    response = client.post("/auth/register", json={"email": email, "username": username, "password": GOOD_PASSWORD, "password_again": GOOD_PASSWORD})
    assert response.status_code == 201
    return response


def sign_in(client, email="haziq@example.com", password=GOOD_PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def use_token(client, token):
    client.cookies.clear()
    client.cookies.set(ACCESS, token)


def test_sign_in_sets_httponly_samesite_cookies(client, make_user):
    make_user()
    response = sign_in(client)
    assert response.status_code == 200
    cookies = response.headers.get_list("set-cookie")
    for name in (ACCESS, REFRESH):
        line = next(c for c in cookies if c.startswith(name + "="))
        assert "HttpOnly" in line
        assert "samesite=lax" in line.lower()


def test_cookies_are_secure_when_switched_on(client, make_user, monkeypatch):
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    make_user()
    cookies = sign_in(client).headers.get_list("set-cookie")
    assert all("Secure" in c for c in cookies if c.startswith((ACCESS, REFRESH)))


def test_me_works_signed_in_and_401_signed_out(client, make_user):
    make_user()
    assert client.get("/me").status_code == 401
    sign_in(client)
    me = client.get("/me")
    assert me.status_code == 200
    assert me.json()["username"] == "haziq"
    assert "email" not in me.json()


def test_signed_out_call_to_a_game_returns_401(client):
    assert client.post("/games/mystery/games").status_code == 401
    assert client.get("/games/quiz/games/abc").status_code == 401


def test_token_has_the_required_claims_and_nothing_private(client, make_user):
    make_user()
    sign_in(client)
    claims = jwt.decode(client.cookies.get(ACCESS), options={"verify_signature": False})
    assert {"sub", "iat", "exp", "jti", "role", "ver"} <= set(claims)
    assert claims["exp"] - claims["iat"] == config.ACCESS_MINUTES * 60
    assert "haziq@example.com" not in json.dumps(claims)
    assert "email" not in claims


def test_tampered_token_is_refused(client, make_user):
    make_user()
    sign_in(client)
    header, payload, signature = client.cookies.get(ACCESS).split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["role"] = "admin"
    use_token(client, f"{header}.{b64(claims)}.{signature}")
    assert client.get("/me").status_code == 401


def test_alg_none_token_is_refused(client, make_user):
    user = make_user()
    claims = {"sub": str(user.id), "iat": int(time.time()), "exp": int(time.time()) + 600, "jti": "x" * 32, "role": "player", "ver": 0}
    use_token(client, f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(claims)}.")
    assert client.get("/me").status_code == 401


def test_token_signed_with_another_secret_is_refused(client, make_user):
    user = make_user()
    claims = {"sub": str(user.id), "iat": int(time.time()), "exp": int(time.time()) + 600, "jti": "y" * 32, "role": "player", "ver": 0}
    use_token(client, jwt.encode(claims, "a-completely-different-secret-0123456789", algorithm="HS256"))
    assert client.get("/me").status_code == 401


def test_expired_token_is_refused(client, make_user):
    user = make_user()
    issued = int(time.time()) - 1200
    claims = {"sub": str(user.id), "iat": issued, "exp": issued + 900, "jti": "z" * 32, "role": "player", "ver": 0}
    use_token(client, jwt.encode(claims, SECRET, algorithm="HS256"))
    assert client.get("/me").status_code == 401


def test_token_for_a_deleted_player_is_refused(client, make_user):
    make_user()
    sign_in(client)
    token = client.cookies.get(ACCESS)
    assert client.post("/me/delete", json={"password": GOOD_PASSWORD}).status_code == 200
    use_token(client, token)
    assert client.get("/me").status_code == 401


def test_sign_out_cancels_the_token(client, make_user):
    make_user()
    sign_in(client)
    token, refresh = client.cookies.get(ACCESS), client.cookies.get(REFRESH)
    assert client.post("/auth/logout").status_code == 200
    use_token(client, token)
    assert client.get("/me").status_code == 401
    client.cookies.clear()
    client.cookies.set(REFRESH, refresh)
    assert client.post("/auth/refresh").status_code == 401


def test_sign_out_everywhere_ends_other_sessions(client, make_user):
    make_user()
    sign_in(client)
    other_device = client.cookies.get(ACCESS)
    sign_in(client)
    assert client.post("/auth/logout-all").status_code == 200
    use_token(client, other_device)
    assert client.get("/me").status_code == 401


def test_old_sessions_die_after_a_password_reset(client, make_user, outbox):
    make_user()
    sign_in(client)
    old_token = client.cookies.get(ACCESS)
    client.post("/auth/forgot", json={"email": "haziq@example.com"})
    _, reset_token = outbox[0]
    assert client.post("/auth/reset", json={"token": reset_token, "password": "brand-new-pass-77", "password_again": "brand-new-pass-77"}).status_code == 200
    use_token(client, old_token)
    assert client.get("/me").status_code == 401


def test_changing_password_ends_old_tokens_but_keeps_this_device(client, make_user):
    make_user()
    sign_in(client)
    old_token = client.cookies.get(ACCESS)
    wrong = client.post("/me/password", json={"current": "not-my-password", "password": "brand-new-pass-77", "password_again": "brand-new-pass-77"})
    assert wrong.status_code == 403
    assert client.post("/me/password", json={"current": GOOD_PASSWORD, "password": "brand-new-pass-77", "password_again": "brand-new-pass-77"}).status_code == 200
    assert client.get("/me").status_code == 200
    use_token(client, old_token)
    assert client.get("/me").status_code == 401


def test_refresh_rotates_and_reuse_ends_the_session(client, make_user):
    make_user()
    sign_in(client)
    first = client.cookies.get(REFRESH)
    assert client.post("/auth/refresh").status_code == 200
    second = client.cookies.get(REFRESH)
    assert second and second != first

    client.cookies.clear()
    client.cookies.set(REFRESH, first)
    stolen = client.post("/auth/refresh")
    assert stolen.status_code == 401
    assert "for your safety" in stolen.json()["error"]["message"]

    client.cookies.clear()
    client.cookies.set(REFRESH, second)
    assert client.post("/auth/refresh").status_code == 401


def test_sixth_wrong_password_gets_429_then_works_after_the_wait(client, make_user, clock):
    make_user()
    for _ in range(5):
        assert sign_in(client, password="wrong-password-1").status_code == 401
    sixth = sign_in(client, password="wrong-password-1")
    assert sixth.status_code == 429
    wait = int(sixth.headers["Retry-After"])
    assert 1 <= wait <= 900
    assert sign_in(client).status_code == 429
    clock[0] += wait + 1
    assert sign_in(client).status_code == 200


def test_successful_sign_in_resets_the_failure_count(client, make_user, clock):
    make_user()
    for _ in range(4):
        sign_in(client, password="wrong-password-1")
    assert sign_in(client).status_code == 200
    for _ in range(5):
        assert sign_in(client, password="wrong-password-1").status_code == 401


def test_spoofed_forwarded_for_does_not_skip_the_limit(client, make_user, clock):
    make_user()
    for n in range(5):
        client.post("/auth/login", json={"email": "haziq@example.com", "password": "wrong-password-1"}, headers={"X-Forwarded-For": f"10.0.0.{n}"})
    blocked = client.post("/auth/login", json={"email": "haziq@example.com", "password": GOOD_PASSWORD}, headers={"X-Forwarded-For": "10.9.9.9"})
    assert blocked.status_code == 429


def test_register_limit(client, clock):
    for n in range(config.LIMITS["register"][0]):
        sign_up(client, email=f"p{n}@example.com", username=f"player_{n}")
    extra = client.post("/auth/register", json={"email": "late@example.com", "username": "late_one", "password": GOOD_PASSWORD, "password_again": GOOD_PASSWORD})
    assert extra.status_code == 429
    assert "Retry-After" in extra.headers


def test_forgot_password_limit(client, clock, outbox):
    for _ in range(config.LIMITS["forgot"][0]):
        assert client.post("/auth/forgot", json={"email": "haziq@example.com"}).status_code == 200
    assert client.post("/auth/forgot", json={"email": "haziq@example.com"}).status_code == 429


def test_game_actions_are_limited_by_player_id(client, make_user, clock, monkeypatch):
    monkeypatch.setitem(config.LIMITS, "action", (2, 60))
    make_user()
    sign_in(client)
    assert client.post("/games/mystery/games").status_code == 503
    assert client.post("/games/mystery/games").status_code == 503
    limited = client.post("/games/mystery/games")
    assert limited.status_code == 429
    assert "Try again in" in limited.json()["error"]["message"]


def test_daily_model_budget(make_user, clock, monkeypatch):
    monkeypatch.setattr(config, "DAILY_TOKEN_BUDGET", 1000)
    user = make_user()
    limits.check_model_budget(user.id)
    limits.spend_tokens(user.id, 1000)
    with pytest.raises(Exception) as caught:
        limits.check_model_budget(user.id)
    assert caught.value.status_code == 429
    clock[0] += 86400
    limits.check_model_budget(user.id)


def test_rate_limit_keys_do_not_contain_emails(client, make_user, clock):
    make_user()
    sign_in(client, password="wrong-password-1")
    keys = limits.client.keys("*")
    assert keys
    assert not any("haziq" in k for k in keys)
