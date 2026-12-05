import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

import case
from games import GameError, GameStore, finish
import logs
import tracing as trace
from service import from_gateway, model_calls, request_context

app = FastAPI(title="Midnight Mansion", docs_url=None, redoc_url=None, openapi_url=None)
store = None


def get_store():
    global store
    if store is None:
        store = GameStore()
    return store


class Ask(BaseModel):
    suspect: str = Field(max_length=10)
    question: str = Field(max_length=2000)
    stream: bool = False


class Search(BaseModel):
    room: str = Field(max_length=10)
    stream: bool = False


class Files(BaseModel):
    question: str = Field(max_length=2000)
    stream: bool = False


class Accuse(BaseModel):
    suspect: str = Field(max_length=10)
    weapon: str = Field(max_length=10)


class Confirm(BaseModel):
    yes: bool
    stream: bool = False


def error(status, code, message):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers={"Cache-Control": "no-store"})


@app.exception_handler(GameError)
async def game_error(request: Request, exc: GameError):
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
logs.setup("mystery")


@app.middleware("http")
async def private_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def respond(events, stream):
    if stream:
        return StreamingResponse((json.dumps(event) + "\n" for event in events), media_type="application/x-ndjson")
    return finish(events)


@app.get("/health")
def health():
    return {"status": "ok", "service": "mystery"}


@app.get("/case")
def public_case(player: str = Depends(from_gateway)):
    return case.public_view()


@app.post("/games")
def new_game(player: str = Depends(from_gateway)):
    return get_store().new_game(player)


@app.get("/games/{game_id}")
def get_game(game_id: str, player: str = Depends(from_gateway)):
    return get_store().view(game_id, player)


@app.post("/games/{game_id}/ask")
def ask(game_id: str, body: Ask, player: str = Depends(from_gateway)):
    return respond(get_store().act(game_id, player, "ask", body.model_dump()), body.stream)


@app.post("/games/{game_id}/search")
def search(game_id: str, body: Search, player: str = Depends(from_gateway)):
    return respond(get_store().act(game_id, player, "search", body.model_dump()), body.stream)


@app.post("/games/{game_id}/files")
def files(game_id: str, body: Files, player: str = Depends(from_gateway)):
    return respond(get_store().act(game_id, player, "files", body.model_dump()), body.stream)


@app.post("/games/{game_id}/accuse")
def accuse(game_id: str, body: Accuse, player: str = Depends(from_gateway)):
    return finish(get_store().act(game_id, player, "accuse", body.model_dump()))


@app.post("/games/{game_id}/confirm")
def confirm(game_id: str, body: Confirm, player: str = Depends(from_gateway)):
    return respond(get_store().confirm(game_id, player, body.yes), body.stream)
