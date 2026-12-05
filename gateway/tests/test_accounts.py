import time
from datetime import timedelta

import pytest
from sqlalchemy import select, text

import accounts
from accounts import AccountError
from conftest import GOOD_PASSWORD
from db import ResetToken, User, now


def register_body(email="haziq@example.com", username="haziq", password=GOOD_PASSWORD, again=None):
    return {"email": email, "username": username, "password": password, "password_again": again or password}


@pytest.mark.parametrize("password, reason", [
    ("short1234", "at least"),
    ("x" * 257, "at most"),
    ("password123", "too common"),
    ("Haziq_The_Detective".lower(), "same as your email or username"),
])
def test_weak_passwords_are_refused(db, password, reason):
    with pytest.raises(AccountError, match=reason):
        accounts.register(db, "haziq@example.com", "haziq_the_detective", password, password)


def test_password_equal_to_email_is_refused(db):
    with pytest.raises(AccountError, match="same as your email"):
        accounts.register(db, "longname@example.com", "haziq", "LONGNAME@example.com", "LONGNAME@example.com")


def test_passwords_must_match(db):
    with pytest.raises(AccountError, match="do not match"):
        accounts.register(db, "haziq@example.com", "haziq", GOOD_PASSWORD, GOOD_PASSWORD + "x")


@pytest.mark.parametrize("username", ["ab", "a" * 21, "bad name", "bad-name", "ädmin", "admin", "ADMIN", "shithead"])
def test_bad_usernames_are_refused(db, username):
    with pytest.raises(AccountError):
        accounts.register(db, "haziq@example.com", username, GOOD_PASSWORD, GOOD_PASSWORD)


def test_bad_email_is_refused(db):
    with pytest.raises(AccountError, match="real email"):
        accounts.register(db, "not-an-email", "haziq", GOOD_PASSWORD, GOOD_PASSWORD)


def test_email_is_trimmed_and_stored_lowercase(db, make_user):
    user = make_user(email="  Haziq@Example.COM  ")
    assert user.email == "haziq@example.com"


def test_duplicate_email_in_different_case_is_refused(db, make_user):
    make_user(email="haziq@example.com", username="haziq")
    with pytest.raises(AccountError) as caught:
        accounts.register(db, "HAZIQ@Example.com", "someone_else", GOOD_PASSWORD, GOOD_PASSWORD)
    assert caught.value.status == 409


def test_duplicate_username_in_different_case_is_refused(db, make_user):
    make_user(email="one@example.com", username="Detective")
    with pytest.raises(AccountError) as caught:
        accounts.register(db, "two@example.com", "dEtEcTiVe", GOOD_PASSWORD, GOOD_PASSWORD)
    assert caught.value.status == 409


def test_database_itself_refuses_duplicate_email_in_other_case(db, make_user):
    make_user(email="haziq@example.com")
    with pytest.raises(Exception):
        db.execute(text("INSERT INTO users (email, username, game_id, password_hash, role, token_version, created_at) "
                        "VALUES ('HAZIQ@EXAMPLE.COM', 'other', 'TQ-TEST0001', 'x', 'player', 0, CURRENT_TIMESTAMP)"))
        db.commit()
    db.rollback()


def test_password_is_stored_only_as_an_argon2_hash(db, make_user):
    make_user(password=GOOD_PASSWORD)
    stored = db.scalar(select(User.password_hash))
    assert stored.startswith("$argon2")
    assert GOOD_PASSWORD not in stored
    assert stored != GOOD_PASSWORD


def test_same_password_gets_a_different_salt(db, make_user):
    make_user(email="a@example.com", username="player_a")
    make_user(email="b@example.com", username="player_b")
    first, second = db.scalars(select(User.password_hash)).all()
    assert first != second


def test_game_id_is_public_and_not_the_email(db, make_user):
    user = make_user()
    assert user.game_id.startswith("TQ-") and len(user.game_id) == 11
    assert "haziq" not in user.game_id.lower()


def test_login_works_with_any_capitals_in_the_email(db, make_user):
    make_user()
    assert accounts.login(db, "HAZIQ@example.com", GOOD_PASSWORD).username == "haziq"


def test_wrong_password_and_unknown_email_look_the_same(client, make_user):
    make_user()
    wrong = client.post("/auth/login", json={"email": "haziq@example.com", "password": "wrong-password-1"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong-password-1"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_wrong_password_and_unknown_email_take_similar_time(db, make_user):
    make_user()

    def timed(email):
        started = time.perf_counter()
        for _ in range(3):
            with pytest.raises(AccountError):
                accounts.login(db, email, "wrong-password-1")
        return time.perf_counter() - started

    known, unknown = timed("haziq@example.com"), timed("nobody@example.com")
    assert 0.33 < known / unknown < 3


def test_forgot_password_reply_is_the_same_for_everyone(client, make_user, outbox):
    make_user()
    known = client.post("/auth/forgot", json={"email": "haziq@example.com"})
    unknown = client.post("/auth/forgot", json={"email": "nobody@example.com"})
    junk = client.post("/auth/forgot", json={"email": "not-an-email"})
    assert known.json() == unknown.json() == junk.json()
    assert known.status_code == unknown.status_code == junk.status_code == 200
    assert [email for email, _ in outbox] == ["haziq@example.com"]


def test_only_the_hash_of_the_reset_token_is_stored(db, make_user):
    make_user()
    _, token = accounts.request_reset(db, "haziq@example.com")
    stored = db.scalar(select(ResetToken.token_hash))
    assert stored == accounts.digest(token)
    assert token not in stored


def test_reset_token_works_once_then_fails(db, make_user):
    make_user()
    _, token = accounts.request_reset(db, "haziq@example.com")
    accounts.reset_password(db, token, "brand-new-pass-77", "brand-new-pass-77")
    assert accounts.login(db, "haziq@example.com", "brand-new-pass-77")
    with pytest.raises(AccountError, match="invalid or has expired"):
        accounts.reset_password(db, token, "another-pass-88", "another-pass-88")


def test_expired_reset_token_fails(db, make_user):
    make_user()
    _, token = accounts.request_reset(db, "haziq@example.com")
    row = db.scalar(select(ResetToken))
    row.expires_at = now() - timedelta(minutes=1)
    db.commit()
    with pytest.raises(AccountError, match="invalid or has expired"):
        accounts.reset_password(db, token, "brand-new-pass-77", "brand-new-pass-77")


def test_reset_follows_the_password_rules(db, make_user):
    make_user()
    _, token = accounts.request_reset(db, "haziq@example.com")
    with pytest.raises(AccountError, match="at least"):
        accounts.reset_password(db, token, "short", "short")


def test_reset_signs_out_every_session(db, make_user):
    user = make_user()
    before = user.token_version
    _, token = accounts.request_reset(db, "haziq@example.com")
    accounts.reset_password(db, token, "brand-new-pass-77", "brand-new-pass-77")
    db.refresh(user)
    assert user.token_version == before + 1


def test_change_password_needs_the_current_password(db, make_user):
    user = make_user()
    with pytest.raises(AccountError, match="current password is wrong"):
        accounts.change_password(db, user, "not-my-password", "brand-new-pass-77", "brand-new-pass-77")
    accounts.change_password(db, user, GOOD_PASSWORD, "brand-new-pass-77", "brand-new-pass-77")
    assert accounts.login(db, "haziq@example.com", "brand-new-pass-77")


def test_change_username_needs_the_current_password(db, make_user):
    user = make_user()
    with pytest.raises(AccountError, match="current password is wrong"):
        accounts.change_username(db, user, "not-my-password", "new_name")
    assert accounts.change_username(db, user, GOOD_PASSWORD, "new_name").username == "new_name"


def test_delete_account_needs_the_password_and_removes_the_player(db, make_user):
    user = make_user()
    with pytest.raises(AccountError):
        accounts.delete_account(db, user, "not-my-password")
    accounts.delete_account(db, user, GOOD_PASSWORD)
    assert db.scalar(select(User)) is None


def test_routes_never_return_the_password_or_its_hash(client, db):
    responses = [
        client.post("/auth/register", json=register_body()),
        client.post("/auth/login", json={"email": "haziq@example.com", "password": GOOD_PASSWORD}),
        client.post("/auth/login", json={"email": "haziq@example.com", "password": "wrong-password-1"}),
        client.post("/auth/register", json=register_body(password="short")),
    ]
    stored = db.scalar(select(User.password_hash))
    for response in responses:
        assert GOOD_PASSWORD not in response.text
        assert "argon2" not in response.text
        assert stored not in response.text
    assert responses[0].status_code == 201
    assert set(responses[0].json()) == {"username", "game_id", "role"}


def test_validation_errors_do_not_echo_the_input(client):
    response = client.post("/auth/login", json={"email": "haziq@example.com", "password": 12345678901})
    assert response.status_code == 422
    assert "12345678901" not in response.text
