import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

import rules
from engine import GameStore
from rules import BadMove
import logs
import tracing as trace
from service import from_gateway, model_calls, request_context

app = FastAPI(title="Quiz Showdown", docs_url=None, redoc_url=None, openapi_url=None)
store = GameStore()


class NewGame(BaseModel):
    topic: str = Field(max_length=100)


class PlayerAnswer(BaseModel):
    choice: int


def error(status, code, message):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(BadMove)
async def bad_move(request: Request, exc: BadMove):
    return error(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def bad_input(request: Request, exc: RequestValidationError):
    return error(422, "bad_input", "Check the fields you sent.")


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return error(exc.status_code, "forbidden" if exc.status_code == 403 else "error", str(exc.detail))


app.middleware("http")(request_context)
app.get("/internal/calls/{trace_id}")(model_calls)
trace.prune()
logs.setup("quiz")


@app.middleware("http")
async def private_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health")
def health():
    return {"status": "ok", "service": "quiz"}


@app.get("/topics")
def topics(player: str = Depends(from_gateway)):
    return {"topics": rules.SUGGESTED_TOPICS, "rounds": rules.ROUNDS, "seconds": rules.ANSWER_SECONDS, "points": rules.POINTS}


@app.post("/games", status_code=201)
def new_game(body: NewGame, player: str = Depends(from_gateway)):
    return store.new_game(player, body.topic).view()


@app.get("/games/{game_id}")
def get_game(game_id: str, player: str = Depends(from_gateway)):
    return store.get(game_id, player).view()


@app.post("/games/{game_id}/answer")
def answer(game_id: str, body: PlayerAnswer, player: str = Depends(from_gateway)):
    game = store.get(game_id, player)
    with game.lock:
        game.answer(body.choice)
        return game.view()


@app.post("/games/{game_id}/next")
def next_round(game_id: str, player: str = Depends(from_gateway)):
    game = store.get(game_id, player)
    with game.lock:
        game.next_round()
        return game.view()
