import threading

import logs
import tracing as trace
import time
from datetime import datetime, timezone

CALLS = []
UNBILLED = {}  # player Game ID -> tokens not yet reported to the gateway
_lock = threading.Lock()


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="milliseconds")


def record(game, step, started, input_tokens, output_tokens, model, outcome="ok", retries=0, ended=None):
    ended = ended or time.time()
    row = {
        "game": game,
        "step": step,
        "started": started,
        "started_at": iso(started),
        "ended_at": iso(ended),
        "latency_s": round(ended - started, 3),
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "model": model,
        "outcome": outcome,
        "retries": retries,
    }
    row["trace_id"] = trace.current_trace.get()
    row["request_id"] = trace.current_request.get()
    player = logs.current_player.get()
    with _lock:
        CALLS.append(row)
        if player:
            UNBILLED[player] = UNBILLED.get(player, 0) + row["input_tokens"] + row["output_tokens"]
    try:
        trace.write(game, "model_call", **{k: v for k, v in row.items() if k not in ("started", "game", "trace_id", "request_id")})
    except OSError:
        pass
    return row


def take_unbilled(player):
    """Tokens this player used since the last report. The gateway adds them to the daily budget."""
    with _lock:
        return UNBILLED.pop(player, 0)


def clear():
    with _lock:
        CALLS.clear()
        UNBILLED.clear()
