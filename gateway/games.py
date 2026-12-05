"""Forward allowed game calls to the three game services, and record finished games.

The page never sends a score. A result is saved only when a game service's own reply
says the game has ended, and each (game, match id) is saved once.
"""
import json
import re
import time
import uuid

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

import limits
import logs
import tracing
from arcade import setting
from db import Result, SessionLocal, User

HEX = r"[0-9a-f]{32}"
GAMES = {
    "mystery": {
        "name": "Midnight Mansion",
        "url": setting("MYSTERY_URL", "http://127.0.0.1:8301"),
        "routes": [
            ("GET", r"case", None),
            ("POST", r"games", "new"),
            ("GET", rf"games/{HEX}", None),
            ("POST", rf"games/{HEX}/(ask|search|files|confirm)", "model"),
            ("POST", rf"games/{HEX}/accuse", None),
        ],
    },
    "kitchen": {
        "name": "Fridge Wars",
        "url": setting("KITCHEN_URL", "http://127.0.0.1:8302"),
        "routes": [
            ("GET", r"allergens", None),
            ("POST", r"orders", "new_model"),
            ("GET", rf"orders/{HEX}", None),
        ],
    },
    "quiz": {
        "name": "Quiz Showdown",
        "url": setting("QUIZ_URL", "http://127.0.0.1:8303"),
        "routes": [
            ("GET", r"topics", None),
            ("POST", r"games", "new_model"),
            ("GET", rf"games/{HEX}", None),
            ("POST", rf"games/{HEX}/(answer|next)", "model"),
        ],
    },
}
TIMEOUT = httpx.Timeout(90.0, connect=3.0)
MAX_BODY = 16_000


class Refused(Exception):
    def __init__(self, status, code, message, headers=None):
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers


def route_for(game, method, path):
    spec = GAMES.get(game)
    if spec is None:
        raise Refused(404, "not_found", "There is no such game.")
    for allowed_method, pattern, kind in spec["routes"]:
        if method == allowed_method and re.fullmatch(pattern, path):
            return spec, kind
    raise Refused(404, "not_found", "That page of the game does not exist.")


def apply_limits(kind, player_id):
    limits.take("action", player_id)
    if kind and kind.startswith("new"):
        limits.take("new_game", player_id)
    if kind and kind.endswith("model"):
        limits.check_model_budget(player_id)


def internal_headers(user, request_id):
    return {
        "X-Internal-Secret": setting("INTERNAL_SECRET"),
        "X-Player-Id": user.game_id,
        "X-Request-Id": request_id,
        "Content-Type": "application/json",
    }


def record(user_id, game, view):
    """Save a finished game once. Returns True when a new row was written."""
    if not isinstance(view, dict):
        return False
    result, match_id = view.get("result"), view.get("id")
    if not isinstance(result, dict) or not isinstance(match_id, str) or not re.fullmatch(HEX, match_id):
        return False
    with SessionLocal() as db:
        db.add(Result(
            user_id=user_id, game=game, match_id=match_id,
            outcome=str(result.get("outcome", ""))[:20],
            points=int(result.get("points") or 0), effort=int(result.get("effort") or 0),
        ))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return False
    board_cache.pop(game, None)
    return True


def charge(user, upstream):
    """Add the tokens the game reports (X-Tokens-Used) to the player's daily AI budget."""
    used = upstream.headers.get("x-tokens-used", "")
    if used.isdigit() and 0 < int(used) < 10_000_000:
        try:
            limits.spend_tokens(user.id, int(used))
        except Exception:
            # The game already answered; do not fail the player's click, but make it visible.
            logs.error("could not record token spend", exc_info=True, event="budget_record_failed", outcome="error")


async def forward(user, game, method, path, body):
    spec, kind = route_for(game, method, path)
    apply_limits(kind, user.id)
    if body is not None and len(body) > MAX_BODY:
        raise Refused(413, "too_big", "That message is too long.")
    request_id = tracing.current_request.get() or "req_" + uuid.uuid4().hex[:16]
    wants_stream = False
    if body:
        try:
            wants_stream = bool(json.loads(body).get("stream")) and game == "mystery"
        except (ValueError, AttributeError):
            raise Refused(422, "bad_input", "Check the fields you sent.")
    client = httpx.AsyncClient(base_url=spec["url"], timeout=TIMEOUT)
    try:
        upstream = await client.send(
            client.build_request(method, "/" + path, content=body or None, headers=internal_headers(user, request_id)),
            stream=True,
        )
    except httpx.TimeoutException:
        await client.aclose()
        raise Refused(504, "game_slow", f"{spec['name']} is taking too long. Please try again.")
    except httpx.HTTPError:
        await client.aclose()
        raise Refused(503, "game_down", f"{spec['name']} is resting right now. Please try again in a minute.")

    if wants_stream and upstream.status_code == 200 and "ndjson" in upstream.headers.get("content-type", ""):
        charge(user, upstream)
        async def lines():
            last_game = None
            try:
                async for line in upstream.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("type") == "game":
                        last_game = event.get("game")
                    yield json.dumps(event) + "\n"
            except httpx.HTTPError:
                yield json.dumps({"type": "error", "error": {"code": "game_down", "message": "The connection to the game dropped. Try again."}}) + "\n"
            finally:
                await upstream.aclose()
                await client.aclose()
                record(user.id, game, last_game)
        return "stream", lines(), request_id

    charge(user, upstream)
    try:
        raw = await upstream.aread()
    finally:
        await upstream.aclose()
        await client.aclose()
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        raise Refused(502, "game_error", f"{spec['name']} sent a reply we could not read. Please try again.")
    if upstream.status_code == 403:
        raise Refused(502, "game_error", f"{spec['name']} refused the gateway. Check INTERNAL_SECRET.")
    if upstream.status_code < 400:
        record(user.id, game, data)
    return upstream.status_code, data, request_id


# ---------------- Leaderboards ----------------

RULES = {
    "mystery": "Most cases solved, then fewest questions used.",
    "kitchen": "Highest total critic score for served dishes, then fewest redos.",
    "quiz": "Most total points across finished games, then most games finished.",
}
CACHE_SECONDS = 30
board_cache = {}


def ranked(db, game):
    rows = db.execute(
        select(
            Result.user_id, User.username, User.game_id,
            func.sum(Result.points), func.sum(Result.effort), func.count(Result.id), func.min(Result.created_at),
        )
        .join(User, User.id == Result.user_id)
        .where(Result.game == game)
        .group_by(Result.user_id, User.username, User.game_id)
    ).all()
    if game == "quiz":
        order = lambda r: (-(r[3] or 0), -r[5], r[6])
    else:
        order = lambda r: (-(r[3] or 0), r[4] or 0, r[6])
    rows = sorted(rows, key=order)
    board = []
    for rank, (user_id, username, game_id, points, effort, played, _) in enumerate(rows, start=1):
        board.append({
            "user_id": user_id, "rank": rank, "username": username, "game_id": game_id,
            "points": int(points or 0), "effort": int(effort or 0), "games": int(played),
        })
    return board


def leaderboard(game, user):
    if game not in GAMES:
        raise Refused(404, "not_found", "There is no such game.")
    cached = board_cache.get(game)
    if cached is None or cached[0] < time.time():
        with SessionLocal() as db:
            cached = (time.time() + CACHE_SECONDS, ranked(db, game))
        board_cache[game] = cached
    board = cached[1]
    strip = lambda row: {k: v for k, v in row.items() if k != "user_id"}
    mine = next((strip(row) for row in board if row["user_id"] == user.id), None)
    return {"game": game, "name": GAMES[game]["name"], "rule": RULES[game], "top": [strip(r) for r in board[:10]], "me": mine}


# ---------------- Stats and achievements ----------------

BADGES = [
    ("case_closed", "Case Closed", "Solve a Midnight Mansion case.", "mystery"),
    ("sharp_eye", "Sharp Eye", "Solve a case using 6 questions or fewer.", "mystery"),
    ("first_plate", "Order Up!", "Get a dish served in Fridge Wars.", "kitchen"),
    ("chefs_kiss", "Chef's Kiss", "Get a perfect 10 from the critic.", "kitchen"),
    ("first_try", "First Try", "Get a dish served with no redos.", "kitchen"),
    ("showtime", "Showtime", "Finish a Quiz Showdown game.", "quiz"),
    ("quiz_ace", "Quiz Ace", "Answer all 5 questions right in one game.", "quiz"),
    ("triple_threat", "Triple Threat", "Finish a game of all three.", "arcade"),
    ("regular", "Arcade Regular", "Finish 10 games in total.", "arcade"),
]


def stats(user):
    with SessionLocal() as db:
        rows = db.execute(select(Result).where(Result.user_id == user.id)).scalars().all()
    per = {g: {"name": GAMES[g]["name"], "finished": 0, "won": 0, "total_points": 0, "best_points": 0} for g in GAMES}
    for r in rows:
        s = per[r.game] if r.game in per else None
        if s is None:
            continue
        s["finished"] += 1
        s["total_points"] += r.points
        s["best_points"] = max(s["best_points"], r.points)
        if r.outcome in ("won", "served", "finished"):
            s["won"] += 1

    def has(test):
        return any(test(r) for r in rows)

    earned = {
        "case_closed": has(lambda r: r.game == "mystery" and r.outcome == "won"),
        "sharp_eye": has(lambda r: r.game == "mystery" and r.outcome == "won" and r.effort <= 6),
        "first_plate": has(lambda r: r.game == "kitchen" and r.outcome == "served"),
        "chefs_kiss": has(lambda r: r.game == "kitchen" and r.outcome == "served" and r.points >= 10),
        "first_try": has(lambda r: r.game == "kitchen" and r.outcome == "served" and r.effort == 0),
        "showtime": has(lambda r: r.game == "quiz"),
        "quiz_ace": has(lambda r: r.game == "quiz" and r.points >= 50),
        "triple_threat": all(per[g]["finished"] > 0 for g in GAMES),
        "regular": len(rows) >= 10,
    }
    return {
        "games": per,
        "finished_total": len(rows),
        "badges": [{"id": i, "name": n, "description": d, "game": g, "earned": earned[i]} for i, n, d, g in BADGES],
    }
