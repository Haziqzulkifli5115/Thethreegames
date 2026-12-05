import os as _os, tempfile as _tempfile
_os.environ.setdefault("TRACE_DIR", _tempfile.mkdtemp(prefix="arcade-traces-"))
_os.environ.setdefault("LOG_DIR", _tempfile.mkdtemp(prefix="arcade-logs-"))
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "kitchen"), str(ROOT / "shared")]
os.environ["LLM_PROVIDER"] = "fake"
os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"

import pytest
from fastapi.testclient import TestClient

STANDARD = ["cooked rice", "eggs", "spring onions", "frozen peas", "butter"]


@pytest.fixture
def kitchen():
    from jobs import Jobs

    return Jobs(inline=True)


@pytest.fixture
def client(monkeypatch):
    import main
    from jobs import Jobs

    monkeypatch.setattr(main, "jobs", Jobs(inline=True))
    return TestClient(main.app)


@pytest.fixture
def headers():
    def make(player="TQ-PLAYER01"):
        return {"x-internal-secret": os.environ["INTERNAL_SECRET"], "x-player-id": player}
    return make
