"""Structured logs: one JSON object per line, from the gateway and every game service.

Each line has the same fields everywhere (brief section 9.3):

  time, service, level, request_id, player_id, game, game_id, step, event,
  model, input_tokens, output_tokens, latency_ms, cost_usd, outcome, message

One click gets one request ID. The gateway makes it, sends it to the game as
X-Request-Id and returns it to the page, so these lines join up across services:
    python scripts/log_stats.py --request req_8f2a...

Lines go to stdout (what `docker compose logs` shows) and to var/logs/<service>.log.
That file is rotated at midnight UTC, and only LOG_DAYS old files (default 7) are kept.
Set LOG_DIR to change the folder, or LOG_DIR=off to log to stdout only.

Never logged: passwords, session or reset tokens, API keys, the internal secret, emails,
secret answers, prompts. Keys with those names are dropped. Strings are scrubbed for
anything that looks like a key, a JWT, a bearer token, a token= value or an email address,
and for the actual secret values the service holds.
"""
import contextvars
import json
import logging
import logging.handlers
import re
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

from arcade import ROOT, setting

current_request = None  # set below from tracing, so traces and logs share one request ID
current_player = contextvars.ContextVar("player_id", default=None)
current_game = contextvars.ContextVar("game", default=None)

FIELDS = (
    "time", "service", "level", "request_id", "player_id", "game", "game_id", "step", "event",
    "model", "input_tokens", "output_tokens", "latency_ms", "cost_usd", "outcome", "message",
)
DROP = {
    "password", "password_again", "current", "token", "access_token", "refresh_token", "reset_token",
    "cookie", "cookies", "authorization", "api_key", "openai_api_key", "secret", "internal_secret",
    "jwt", "jwt_secret", "db_password", "email", "prompt", "prompts", "messages", "system",
    "killer", "weapon_answer", "solution", "correct", "correct_answer", "answer_key", "key",
}
SCRUB = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "[key]"),
    (re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"), "[jwt]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]+"), "Bearer [token]"),
    (re.compile(r"(?i)(token|password|secret|api_key)=[^\s&\"']+"), r"\1=[hidden]"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "[email]"),
]
SECRET_SETTINGS = ("OPENAI_API_KEY", "INTERNAL_SECRET", "JWT_SECRET", "DB_PASSWORD")
MAX_TEXT = 300
GAMES = ("mystery", "kitchen", "quiz")

# Events that show an attack, a refusal or a failed safety check: logged as WARNING.
WARN_WORDS = ("rejected", "failed", "refused", "blocked", "invalid", "repeated", "error", "skipped", "limited")

_logger = logging.getLogger("arcade")
_service = None
_secret_values = None


def _secrets():
    global _secret_values
    if _secret_values is None:
        values = []
        for name in SECRET_SETTINGS:
            try:
                value = setting(name, "") or ""
            except Exception:
                value = ""
            if len(value) >= 8:
                values.append(value)
        _secret_values = values
    return _secret_values


def scrub(text):
    text = str(text)
    for value in _secrets():
        if value in text:
            text = text.replace(value, "[secret]")
    for pattern, replacement in SCRUB:
        text = pattern.sub(replacement, text)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "..."


def clean(value, depth=0):
    """Safe copy of a field value: secrets dropped or scrubbed, long text cut."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, dict):
        if depth > 2:
            return "[...]"
        return {str(k): clean(v, depth + 1) for k, v in list(value.items())[:20] if str(k).lower() not in DROP}
    if isinstance(value, (list, tuple, set)):
        if depth > 2:
            return "[...]"
        return [clean(v, depth + 1) for v in list(value)[:20]]
    return scrub(value)


def price():
    try:
        return float(setting("OPENAI_PRICE_INPUT_PER_M", "0") or 0), float(setting("OPENAI_PRICE_OUTPUT_PER_M", "0") or 0)
    except ValueError:
        return 0.0, 0.0


def cost(input_tokens, output_tokens):
    per_in, per_out = price()
    return round((input_tokens or 0) * per_in / 1e6 + (output_tokens or 0) * per_out / 1e6, 8)


class JsonFormatter(logging.Formatter):
    def format(self, record):
        fields = dict(getattr(record, "fields", None) or {})
        row = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(record.msecs):03d}Z",
            "service": _service or "arcade",
            "level": record.levelname,
            "request_id": fields.pop("request_id", None) or (current_request.get() if current_request else None),
            "player_id": fields.pop("player_id", None) or current_player.get(),
            "game": fields.pop("game", None) or current_game.get() or (_service if _service in GAMES else None),
        }
        if record.name != "arcade":
            fields.setdefault("logger", record.name)
            fields.setdefault("event", "library")
        row["message"] = record.getMessage()
        if record.exc_info:
            kind, error, tb = record.exc_info
            fields["error"] = f"{kind.__name__}: {error}"
            fields["traceback"] = "".join(traceback.format_exception(kind, error, tb))[-2000:]
        for name, value in fields.items():
            if name.lower() in DROP or value is None:
                continue
            row[name] = clean(value) if name != "traceback" else _scrub_long(value)
        row["message"] = scrub(row["message"])
        ordered = {name: row[name] for name in FIELDS if row.get(name) is not None}
        ordered.update({k: v for k, v in row.items() if k not in ordered and v is not None})
        return json.dumps(ordered, default=str, ensure_ascii=False)


def _scrub_long(text):
    text = str(text)
    for value in _secrets():
        text = text.replace(value, "[secret]")
    for pattern, replacement in SCRUB:
        text = pattern.sub(replacement, text)
    return text


def setup(service):
    """Send this service's logs, and uvicorn's, to stdout and a rotating file as JSON lines."""
    global _service, current_request
    import tracing
    current_request = tracing.current_request
    if _service == service:
        return _logger
    _service = service
    formatter = JsonFormatter()
    handlers = [logging.StreamHandler(sys.stdout)]
    folder = setting("LOG_DIR", str(ROOT / "var" / "logs"))
    if folder.strip().lower() not in ("off", "none", "false", "0"):
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
            handlers.append(logging.handlers.TimedRotatingFileHandler(
                Path(folder) / f"{service}.log", when="midnight", utc=True,
                backupCount=int(setting("LOG_DAYS", "7")), encoding="utf-8", delay=True,
            ))
        except OSError:
            pass
    for handler in handlers:
        handler.setFormatter(formatter)
    level = getattr(logging, str(setting("LOG_LEVEL", "info")).upper(), logging.INFO)
    _logger.handlers[:] = handlers
    _logger.setLevel(level)
    _logger.propagate = False
    # Libraries (uvicorn, httpx, LiteLLM...) also come out as JSON, warnings and up only.
    root = logging.getLogger()
    root.handlers[:] = handlers
    root.setLevel(logging.WARNING)
    for name in ("uvicorn", "uvicorn.error"):
        lib = logging.getLogger(name)
        lib.handlers[:] = handlers
        lib.propagate = False
    # We write our own access line with the request ID; uvicorn's plain one is switched off.
    access = logging.getLogger("uvicorn.access")
    access.handlers[:] = []
    access.propagate = False
    access.disabled = True
    return _logger


def log(level, message, **fields):
    _logger.log(level, message, extra={"fields": fields})


def info(message, **fields):
    log(logging.INFO, message, **fields)


def warning(message, **fields):
    log(logging.WARNING, message, **fields)


def error(message, exc_info=False, **fields):
    _logger.log(logging.ERROR, message, exc_info=exc_info, extra={"fields": fields})


def from_trace(row):
    """Every trace line (a model call or a decision code made) also becomes a log line."""
    if _service is None:
        return
    kind = row.get("kind")
    trace_id = str(row.get("trace_id") or "")
    fields = {
        "request_id": row.get("request_id"),
        "player_id": row.get("player") or row.get("player_id"),
        "game": row.get("service"),
        "game_id": trace_id.split(":")[0] or None,
    }
    if ":" in trace_id:
        fields["round"] = trace_id.split(":", 1)[1]
    skip = {"time", "service", "kind", "trace_id", "request_id", "player", "player_id"}
    if kind == "model_call":
        tokens_in, tokens_out = row.get("input_tokens", 0), row.get("output_tokens", 0)
        fields.update(
            event="model_call", step=row.get("step"), model=row.get("model"),
            input_tokens=tokens_in, output_tokens=tokens_out,
            latency_ms=int(round(float(row.get("latency_s") or 0) * 1000)),
            cost_usd=0.0 if row.get("model") == "fake" else cost(tokens_in, tokens_out),  # the practice model is free
            outcome=row.get("outcome", "ok"),
        )
        if row.get("retries"):
            fields["retries"] = row["retries"]
        outcome = str(fields["outcome"])
        level = logging.INFO if outcome == "ok" else logging.WARNING
        log(level, f"model call {fields['step']} {outcome}", **fields)
        return
    name = str(row.get("event") or kind or "event")
    extras = {k: v for k, v in row.items() if k not in skip and k != "event"}
    warn = any(word in name for word in WARN_WORDS)
    fields.update(event=name, step=extras.pop("step", None), outcome=extras.pop("outcome", None) or ("rejected" if warn else "ok"))
    fields.update(extras)
    log(logging.WARNING if warn else logging.INFO, name.replace("_", " "), **fields)
