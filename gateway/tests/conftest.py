import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "gateway"), str(ROOT / "shared")]
TEST_DB = Path(tempfile.mkdtemp()) / "gateway_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["SMTP_HOST"] = "localhost"
os.environ["REDIS_URL"] = "redis://127.0.0.1:1/0"
os.environ["JWT_SECRET"] = "test-jwt-secret-that-is-long-enough-0123456789"
os.environ["COOKIE_SECURE"] = "false"
os.environ["TRUSTED_PROXIES"] = ""
os.environ["INTERNAL_SECRET"] = "test-internal-secret"
os.environ["LOG_DIR"] = tempfile.mkdtemp(prefix="arcade-logs-")
for _name in ("MYSTERY_URL", "KITCHEN_URL", "QUIZ_URL"):
    os.environ[_name] = "http://127.0.0.1:1"

import fakeredis
import pytest
from fastapi.testclient import TestClient

import db as database
import limits

GOOD_PASSWORD = "snowy-manor-2026"


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    database.Base.metadata.drop_all(database.engine)
    database.Base.metadata.create_all(database.engine)
    monkeypatch.setattr(limits, "client", fakeredis.FakeRedis(decode_responses=True))
    import games
    games.board_cache.clear()
    yield


@pytest.fixture
def db():
    session = database.SessionLocal()
    yield session
    session.close()


@pytest.fixture
def client():
    import main

    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def outbox(monkeypatch):
    import mailer

    sent = []
    monkeypatch.setattr(mailer, "send_reset", lambda email, token: sent.append((email, token)) or True)
    return sent


@pytest.fixture
def make_user(db):
    import accounts

    def make(email="haziq@example.com", username="haziq", password=GOOD_PASSWORD):
        return accounts.register(db, email, username, password, password)
    return make


@pytest.fixture
def clock(monkeypatch):
    moment = [1_800_000_000.0]
    monkeypatch.setattr(limits, "clock", lambda: moment[0])
    return moment
