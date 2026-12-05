"""TRUSTED_PROXIES accepts IPs, networks and host names (the Docker page container)."""
import socket

import config
import security


def test_exact_ip_network_and_hostname(monkeypatch):
    security._resolved.clear()
    monkeypatch.setattr(config, "TRUSTED_PROXIES", {"127.0.0.1", "10.9.0.0/16", "web"})
    monkeypatch.setattr(socket, "gethostbyname_ex", lambda name: (name, [], ["172.18.0.5"]) if name == "web" else (_ for _ in ()).throw(OSError()))
    assert security.trusted_proxy("127.0.0.1")
    assert security.trusted_proxy("10.9.4.20")
    assert security.trusted_proxy("172.18.0.5")
    assert not security.trusted_proxy("172.18.0.6")
    assert not security.trusted_proxy("8.8.8.8")
    assert not security.trusted_proxy("unknown")


def test_untrusted_peer_cannot_choose_its_ip(monkeypatch):
    security._resolved.clear()
    monkeypatch.setattr(config, "TRUSTED_PROXIES", {"web"})
    monkeypatch.setattr(socket, "gethostbyname_ex", lambda name: (name, [], ["172.18.0.5"]))

    class Req:
        def __init__(self, peer, forwarded):
            self.client = type("C", (), {"host": peer})()
            self.headers = {"x-forwarded-for": forwarded}

    assert security.client_ip(Req("172.18.0.5", "203.0.113.7")) == "203.0.113.7"
    assert security.client_ip(Req("172.18.0.9", "203.0.113.7")) == "172.18.0.9"


def test_rate_limits_can_live_in_memory():
    """The Player build runs one gateway process: REDIS_URL=memory:// keeps the counters in it."""
    import limits
    store = limits.connect("memory://")
    store.incr("x")
    assert store.get("x") == "1"


def test_mail_signs_in_over_tls_when_an_account_is_given(monkeypatch):
    import mailer
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None, context=None):
            calls.append(("connect", host, port))
        def starttls(self, context=None):
            calls.append(("starttls",))
        def login(self, user, password):
            calls.append(("login", user))
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def send_message(self, message):
            calls.append(("send", message["To"]))

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "player@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    assert mailer.send_reset("player@gmail.com", "tok")
    assert calls == [("connect", "smtp.gmail.com", 587), ("starttls",), ("login", "player@gmail.com"), ("send", "player@gmail.com")]
