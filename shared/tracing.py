"""Traces: what happened in one game, one cooking job or one quiz round.

Each game service appends one JSON object per line to var/traces/<game>.jsonl:
model calls (step, model, tokens, latency, outcome) and the decisions code made
(input rejected, allergy check failed, accusation judged, round scored...).

Traces hold ids and outcomes, never the secret answer, passwords, keys or full
prompts. Files older than TRACE_DAYS (default 7) are deleted when a service starts.
Read one with:  python scripts/show_trace.py <game id | job id | round id>
"""
import contextvars
import json
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import logs
from arcade import ROOT, setting

current_trace = contextvars.ContextVar("trace_id", default=None)
current_request = contextvars.ContextVar("request_id", default=None)
_lock = threading.Lock()
SECRET_FIELDS = {"killer", "weapon_answer", "solution", "key", "correct_answer", "password", "api_key", "prompt"}


def trace_dir():
    return Path(setting("TRACE_DIR", str(ROOT / "var" / "traces")))


def prune(days=None):
    days = float(days if days is not None else setting("TRACE_DAYS", "7"))
    folder = trace_dir()
    if not folder.exists():
        return
    cutoff = time.time() - days * 86400
    for path in folder.glob("*.jsonl*"):
        if path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)


def write(game, kind, **fields):
    row = {
        "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "service": game,
        "trace_id": fields.pop("trace_id", None) or current_trace.get(),
        "request_id": fields.pop("request_id", None) or current_request.get(),
        "kind": kind,
    }
    player = fields.pop("player", None) or logs.current_player.get()
    if player:
        row["player"] = player
    row.update({k: v for k, v in fields.items() if k not in SECRET_FIELDS})
    try:
        logs.from_trace(row)
    except Exception:
        pass
    folder = trace_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with _lock, open(folder / f"{game}.jsonl", "a", encoding="utf-8") as out:
        out.write(json.dumps(row, default=str) + "\n")
    return row


def event(game, name, **fields):
    """A decision code made, e.g. event("kitchen", "allergy_check_failed", allergens=["egg"])."""
    return write(game, "event", event=name, **fields)


@contextmanager
def span(trace_id, request_id=None, player=None):
    """Everything recorded inside belongs to this trace (and request and player, if known)."""
    t = current_trace.set(trace_id)
    r = current_request.set(request_id) if request_id else None
    p = logs.current_player.set(player) if player else None
    try:
        yield
    finally:
        current_trace.reset(t)
        if r is not None:
            current_request.reset(r)
        if p is not None:
            logs.current_player.reset(p)


def read(trace_id):
    rows = []
    for path in sorted(trace_dir().glob("*.jsonl")):
        with open(path, encoding="utf-8") as lines:
            for line in lines:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if str(row.get("trace_id") or "").startswith(trace_id):
                    rows.append(row)
    return sorted(rows, key=lambda r: r["time"])
