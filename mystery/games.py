import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

import case
import llm
import tracing as trace
from arcade import setting
from graph import build_graph

CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
GAME_ID = re.compile(r"[0-9a-f]{32}")
MODEL_ACTIONS = {"ask", "search", "files"}


class GameError(Exception):
    def __init__(self, message, status=400, code="bad_request"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def clean_text(text, limit):
    if not isinstance(text, str):
        raise GameError("Type a question.", 422, "bad_input")
    text = " ".join(CONTROL_CHARACTERS.sub(" ", text).split())
    # Player text goes inside <detective> tags: angle brackets would let it close the tag early.
    text = text.replace("<", "\u2039").replace(">", "\u203a")
    if len(text) < 2:
        raise GameError("Type a longer question.", 422, "bad_input")
    if len(text) > limit:
        raise GameError(f"Keep your question under {limit} characters.", 422, "too_long")
    return text


def pending_interrupt(snapshot):
    items = list(getattr(snapshot, "interrupts", ()) or ())
    if not items:
        for task in snapshot.tasks or ():
            items.extend(getattr(task, "interrupts", ()) or ())
    return items[0].value if items else None


class GameStore:
    def __init__(self, path=None):
        path = Path(path or setting("MYSTERY_DB", str(Path(__file__).parent / "var" / "mystery.db")))
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.meta = sqlite3.connect(path, check_same_thread=False)
        self.meta.execute("CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, owner TEXT NOT NULL, created_at REAL NOT NULL)")
        self.meta.commit()
        self.graph = build_graph(SqliteSaver(sqlite3.connect(path, check_same_thread=False)))

    def config(self, game_id):
        return {"configurable": {"thread_id": game_id}}

    def new_game(self, owner):
        game_id = uuid.uuid4().hex
        trace.event("mystery", "game_started", trace_id=game_id, player=owner)
        with self.lock:
            self.meta.execute("INSERT INTO games (id, owner, created_at) VALUES (?, ?, ?)", (game_id, owner, time.time()))
            self.meta.commit()
        return self.view(game_id, owner)

    def check_owner(self, game_id, owner):
        if not GAME_ID.fullmatch(game_id or ""):
            raise GameError("Game not found.", 404, "not_found")
        with self.lock:
            row = self.meta.execute("SELECT owner FROM games WHERE id = ?", (game_id,)).fetchone()
        if not row or row[0] != owner:
            raise GameError("Game not found.", 404, "not_found")

    def snapshot(self, game_id):
        snapshot = self.graph.get_state(self.config(game_id))
        return snapshot.values or {}, pending_interrupt(snapshot)

    def view(self, game_id, owner):
        self.check_owner(game_id, owner)
        values, pending = self.snapshot(game_id)
        status = values.get("status", "playing")
        used = values.get("questions_used", 0)
        result = None
        if status in ("won", "lost"):
            result = {"outcome": status, "points": 1 if status == "won" else 0, "effort": used}
        return {
            "id": game_id,
            "status": status,
            "questions_used": used,
            "questions_left": max(0, case.MAX_QUESTIONS - used),
            "clues": case.clue_texts(values.get("clues", [])),
            "searched": values.get("searched", []),
            "history": values.get("history", []),
            "pending_confirm": pending,
            "result": result,
        }

    def prepare(self, game_id, owner, action, data):
        self.check_owner(game_id, owner)
        try:
            return self._prepare(game_id, action, data)
        except GameError as error:
            trace.event("mystery", "input_rejected", trace_id=game_id, action=action, code=error.code)
            raise

    def _prepare(self, game_id, action, data):
        values, pending = self.snapshot(game_id)
        if values.get("status", "playing") != "playing":
            raise GameError("This case is closed.", 409, "game_over")
        if pending:
            raise GameError("Answer the question first: are you sure about your accusation?", 409, "confirm_pending")
        if action in MODEL_ACTIONS and values.get("tokens_used", 0) >= case.MAX_TOKENS_PER_GAME:
            raise GameError("This case has used up its budget. Time to make your accusation.", 409, "budget_spent")

        if action == "ask":
            if data.get("suspect") not in case.SUSPECTS:
                raise GameError("Pick a suspect from the list.", 422, "bad_input")
            if values.get("questions_used", 0) >= case.MAX_QUESTIONS:
                raise GameError("You have no questions left. Time to make your accusation.", 409, "no_questions")
            return {"action": "ask", "suspect": data["suspect"], "question": clean_text(data.get("question"), case.MAX_QUESTION_LENGTH)}
        if action == "search":
            if data.get("room") not in case.ROOMS:
                raise GameError("Pick a room from the list.", 422, "bad_input")
            return {"action": "search", "room": data["room"]}
        if action == "files":
            return {"action": "files", "question": clean_text(data.get("question"), case.MAX_QUESTION_LENGTH)}
        if action == "accuse":
            if data.get("suspect") not in case.SUSPECTS or data.get("weapon") not in case.WEAPONS:
                raise GameError("Pick a suspect and a weapon from the lists.", 422, "bad_input")
            return {"action": "accuse", "suspect": data["suspect"], "weapon": data["weapon"]}
        raise GameError("Unknown action.", 400, "bad_action")

    def events(self, game_id, owner, payload):
        try:
            for chunk in self.graph.stream(payload, self.config(game_id), stream_mode="custom"):
                if isinstance(chunk, dict) and chunk.get("token"):
                    yield {"type": "token", "text": chunk["token"]}
        except llm.ModelFailed:
            trace.event("mystery", "model_failed", trace_id=game_id, state_changed=False)
            yield {"type": "error", "error": {"code": "model_failed", "message": "The suspect is lost in thought. Nothing was changed, so try again."}}
        except Exception:
            trace.event("mystery", "game_error", trace_id=game_id, state_changed=False)
            yield {"type": "error", "error": {"code": "game_error", "message": "Something went wrong in the game. Nothing was changed, so try again."}}
        yield {"type": "game", "game": self.view(game_id, owner)}

    def act(self, game_id, owner, action, data):
        turn = self.prepare(game_id, owner, action, data)
        if action == "accuse":
            trace.event("mystery", "confirm_requested", trace_id=game_id, suspect=turn["suspect"], weapon=turn["weapon"])
        return self.events(game_id, owner, {"turn": turn})

    def confirm(self, game_id, owner, yes):
        self.check_owner(game_id, owner)
        _, pending = self.snapshot(game_id)
        if not pending:
            raise GameError("There is no accusation waiting for an answer.", 409, "no_pending")
        return self.events(game_id, owner, Command(resume=bool(yes)))


def finish(events):
    game = None
    for event in events:
        if event["type"] == "error":
            raise GameError(event["error"]["message"], 503, event["error"]["code"])
        if event["type"] == "game":
            game = event["game"]
    return game
