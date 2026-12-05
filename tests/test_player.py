"""Player build (brief section 10): page server, launcher settings, and what the build ships."""
import json
import re
import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "player")]

import launcher  # noqa: E402
import web_server  # noqa: E402


def test_page_server_allow_list_matches_nuxt():
    """The Player build must forward exactly what the Nuxt server route forwards."""
    source = (ROOT / "web" / "server" / "api" / "[...path].ts").read_text(encoding="utf-8")
    nuxt = re.findall(r"\['(GET|POST)', /(.+)/\],?$", source, flags=re.M)
    ours = [(method, pattern.pattern) for method, pattern in web_server.ALLOWED]
    assert [(m, p.replace("\\/", "/")) for m, p in nuxt] == ours


@pytest.mark.parametrize("method,path,ok", [
    ("GET", "health", True), ("POST", "auth/login", True), ("GET", "games/quiz/games/abc", True),
    ("GET", "auth/login", False), ("POST", "internal/calls/abcdefgh", False), ("GET", "games/quiz/../me", False),
    ("PUT", "me", False), ("GET", "docs", False), ("POST", "games/quiz/" + "a" * 81, False),
])
def test_page_server_forwards_only_allowed_paths(method, path, ok):
    assert web_server.allowed(method, path) is ok


@pytest.fixture
def pages(tmp_path):
    (tmp_path / "_nuxt").mkdir()
    (tmp_path / "_nuxt" / "app.js").write_text("console.log(1)")
    (tmp_path / "200.html").write_text('<div id="__nuxt"></div>')
    (tmp_path / "index.html").write_text('<div id="__nuxt"></div>')
    return tmp_path


def test_page_server_serves_the_app_and_refuses_the_rest(pages):
    from starlette.testclient import TestClient
    with TestClient(web_server.create_app(pages, "http://127.0.0.1:9")) as client:
        home = client.get("/games/quiz")
        assert home.status_code == 200 and "__nuxt" in home.text
        assert home.headers["x-frame-options"] == "DENY" and home.headers["x-content-type-options"] == "nosniff"
        assert client.get("/_nuxt/app.js").headers["cache-control"].startswith("public")
        assert client.get("/_nuxt/missing.js").status_code == 404
        assert client.get("/../secrets.json").status_code in (200, 404)  # never a file outside the pages
        assert "secret" not in client.get("/..%2fsecrets.json").text
        refused = client.post("/api/internal/calls/abcdefgh")
        assert refused.status_code == 404 and refused.json()["error"]["code"] == "not_found"
        down = client.get("/api/health")
        assert down.status_code == 503 and down.json()["error"]["code"] == "gateway_down"
        assert "server" not in down.headers


def test_page_server_keeps_every_cookie(pages, monkeypatch):
    import httpx
    from starlette.testclient import TestClient

    def gateway(request):
        assert request.headers["x-forwarded-for"] == "testclient"
        async def body():
            yield b'{"ok": true}'
        return httpx.Response(200, content=body(), headers=[("content-type", "application/json"), ("set-cookie", "a=1; HttpOnly"),
                                                           ("set-cookie", "b=2; HttpOnly"), ("server", "uvicorn")])

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(gateway), **kw))
    with TestClient(web_server.create_app(pages, "http://gateway.test")) as client:
        reply = client.post("/api/auth/login", json={}, headers={"x-forwarded-for": "6.6.6.6"})
    assert reply.status_code == 200
    assert reply.headers.get_list("set-cookie") == ["a=1; HttpOnly", "b=2; HttpOnly"]
    assert "server" not in reply.headers and reply.headers["cache-control"] == "no-store"


def test_settings_and_secrets_stay_in_the_players_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCADE_DATA_DIR", str(tmp_path))
    folder = launcher.data_dir()
    keys = launcher.load_secrets(folder)
    assert len(keys["jwt_secret"]) >= 32 and keys["jwt_secret"] != keys["internal_secret"]
    assert launcher.load_secrets(folder) == keys  # made once, then kept (an update keeps them)
    launcher.write_private(folder / "settings.json", {"api_key": "sk-test"})
    assert launcher.load_settings(folder)["api_key"] == "sk-test"


def test_service_environment(tmp_path):
    where = launcher.layout()
    ports = {"web": 3100, "gateway": 8300, "mystery": 8301, "kitchen": 8302, "quiz": 8303}
    keys = {"jwt_secret": "j" * 40, "internal_secret": "i" * 40}
    settings = {"api_key": "sk-player", "model": "m1", "email": "me@gmail.com", "email_password": "app-pass"}
    _, gateway = launcher.environment("gateway", where, tmp_path, settings, keys, ports, practice=False)
    assert gateway["DATABASE_URL"].startswith("sqlite:///") and gateway["REDIS_URL"] == "memory://"
    assert gateway["SMTP_HOST"] == "smtp.gmail.com" and gateway["SMTP_USER"] == "me@gmail.com"
    assert gateway["SITE_URL"] == "http://127.0.0.1:3100" and gateway["ARCADE_NO_DOTENV"] == "1"
    assert "LLM_API_KEY" not in gateway  # the gateway never needs the model key
    _, game = launcher.environment("quiz", where, tmp_path, settings, keys, ports, practice=False)
    assert game["LLM_API_KEY"] == "sk-player" and game["LLM_PROVIDER"] == "openai" and game["LLM_MODEL"] == "m1"
    assert "JWT_SECRET" not in game and "SMTP_PASSWORD" not in game
    _, practice = launcher.environment("quiz", where, tmp_path, settings, keys, ports, practice=True)
    assert practice["LLM_PROVIDER"] == "fake" and practice["LLM_API_KEY"] == ""
    other = {**settings, "provider": "anthropic", "model": "claude-test", "api_key": "sk-ant-x"}
    _, chosen = launcher.environment("kitchen", where, tmp_path, other, keys, ports, practice=False)
    assert chosen["LLM_PROVIDER"] == "anthropic" and chosen["LLM_MODEL"] == "claude-test" and chosen["LLM_API_KEY"] == "sk-ant-x"
    _, no_mail = launcher.environment("gateway", where, tmp_path, {"api_key": "k"}, keys, ports, practice=False)
    assert "SMTP_HOST" not in no_mail  # then the login page says "Password reset is off"


def test_busy_ports_are_replaced():
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        old = dict(launcher.PREFERRED_PORTS)
        launcher.PREFERRED_PORTS["web"] = taken
        try:
            ports = launcher.pick_ports()
        finally:
            launcher.PREFERRED_PORTS.clear()
            launcher.PREFERRED_PORTS.update(old)
    assert ports["web"] != taken and len(set(ports.values())) == len(ports)


def test_smtp_guess():
    assert launcher.smtp_for("a@yahoo.com") == ("smtp.mail.yahoo.com", 465)
    assert launcher.smtp_for("a@example.org") == ("", 587)
    assert launcher.smtp_for("a@example.org", "mail.example.org:465") == ("mail.example.org", 465)


def test_build_refuses_to_ship_developer_data(tmp_path):
    import build
    app = tmp_path / "app"
    (app / "code" / "gateway").mkdir(parents=True)
    (app / "code" / "gateway" / "main.py").write_text("print('ok')")
    build.check_clean(app)
    (app / "code" / ".env").write_text("OPENAI_API_KEY=x")
    with pytest.raises(SystemExit):
        build.check_clean(app)


def test_installers_contain_no_key_or_account():
    for path in (ROOT / "player").rglob("*"):
        if path.is_file() and path.suffix in (".py", ".iss", ".sh", ".desktop", ""):
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert not re.search(r"sk-(proj|svcacct)-[A-Za-z0-9]", text), path


def test_developer_setup_makes_env_with_fresh_secrets_and_never_overwrites(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import dev
    (tmp_path / ".env.example").write_text((ROOT / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(dev, "ROOT", tmp_path)
    dev.make_env()
    first = (tmp_path / ".env").read_text(encoding="utf-8")
    values = dict(line.split("=", 1) for line in first.splitlines() if "=" in line and not line.startswith("#"))
    assert values["DB_PORT"] == "55432" and values["REDIS_URL"].startswith("redis://localhost")
    assert len(values["JWT_SECRET"]) >= 32 and values["JWT_SECRET"] != values["INTERNAL_SECRET"]
    assert values["LLM_API_KEY"] == ""  # the developer adds their own key
    (tmp_path / ".env").write_text("MINE=1\n")
    dev.make_env()
    assert (tmp_path / ".env").read_text() == "MINE=1\n"


def test_services_need_a_python_crewai_supports():
    sys.path.insert(0, str(ROOT / "scripts"))
    import dev
    assert (3, 14) not in dev.SUPPORTED and (3, 12) in dev.SUPPORTED
