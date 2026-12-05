import hmac
import re
import time

import logs
import recorder
import tracing as trace

from fastapi import Depends, Header, HTTPException

from arcade import setting

PLAYER_PATTERN = re.compile(r"[A-Za-z0-9_\-]{1,40}")


def from_gateway(x_internal_secret: str = Header(default=""), x_player_id: str = Header(default="")):
    expected = setting("INTERNAL_SECRET")
    if not hmac.compare_digest(x_internal_secret.encode(), expected.encode()) or not PLAYER_PATTERN.fullmatch(x_player_id):
        raise HTTPException(403, "Only the gateway may call this.")
    return x_player_id


REQUEST_ID = re.compile(r"req_[0-9a-f]{8,32}")


async def request_context(request, call_next):
    """Middleware: keep the gateway's X-Request-Id so every trace and log line of one click
    shares it, and write one access line per request (path, status, time; never the body)."""
    rid = request.headers.get("x-request-id", "")
    player = request.headers.get("x-player-id", "")
    token = trace.current_request.set(rid if REQUEST_ID.fullmatch(rid) else None)
    who = logs.current_player.set(player if PLAYER_PATTERN.fullmatch(player) else None)
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        if logs.current_player.get():
            # Tokens this player's model calls used (a kitchen job's arrive on the next poll).
            response.headers["X-Tokens-Used"] = str(recorder.take_unbilled(logs.current_player.get()))
        return response
    except Exception:
        logs.error("request crashed", exc_info=True, event="request_failed", outcome="error",
                   method=request.method, path=request.url.path)
        raise
    finally:
        latency = int((time.perf_counter() - started) * 1000)
        outcome = "ok" if status < 400 else ("rejected" if status < 500 else "error")
        level = logs.logging.INFO if status < 400 else (logs.logging.WARNING if status < 500 else logs.logging.ERROR)
        if request.url.path != "/health":
            logs.log(level, f"{request.method} {request.url.path} {status}", event="request", method=request.method,
                     path=request.url.path, status=status, latency_ms=latency, outcome=outcome,
                     game_id=game_id_from(request.url.path))
        logs.current_player.reset(who)
        trace.current_request.reset(token)


GAME_ID = re.compile(r"/(?:games|orders)/([0-9a-f]{32})")


def game_id_from(path):
    match = GAME_ID.search(path)
    return match.group(1) if match else None


TRACE_ID = re.compile(r"[A-Za-z0-9_\-]{8,64}(:r\d{1,2})?")


def model_calls(trace_id: str, player: str = Depends(from_gateway)):
    """Internal: the model calls recorded for one game, job or quiz round (used by report.py).

    Only token counts, timings and outcomes: trace rows never hold prompts or answers.
    The gateway does not forward this path, so players cannot reach it.
    """
    if not TRACE_ID.fullmatch(trace_id):
        raise HTTPException(422, "Bad trace id.")
    return {"calls": [row for row in trace.read(trace_id) if row.get("kind") == "model_call"]}
