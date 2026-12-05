import os as _os, tempfile as _tempfile
_os.environ.setdefault("TRACE_DIR", _tempfile.mkdtemp(prefix="arcade-traces-"))
_os.environ.setdefault("LOG_DIR", _tempfile.mkdtemp(prefix="arcade-logs-"))
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "mystery"), str(ROOT / "shared")]
os.environ["LLM_PROVIDER"] = "fake"
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path):
    import main
    from games import GameStore

    main.store = GameStore(tmp_path / "mystery.db")
    return TestClient(main.app)


@pytest.fixture
def headers():
    def make(player="TQ-PLAYER01"):
        return {"x-internal-secret": os.environ["INTERNAL_SECRET"], "x-player-id": player}
    return make
