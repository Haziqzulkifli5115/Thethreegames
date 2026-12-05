import re
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

import accounts
import config
import games
import limits
import logs
import mailer
import security
import tracing
from accounts import AccountError
from db import SessionLocal, get_db, init_db

FORGOT_REPLY = "If that email has an account, a link is on its way."
logs.setup("gateway")
GAME_PATH = re.compile(r"^/games/(mystery|kitchen|quiz)/(?:[a-z]+/)?([0-9a-f]{32})?")


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="AI Arcade gateway", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


class Register(BaseModel):
    email: str = Field(max_length=320)
    username: str = Field(max_length=64)
    password: str = Field(max_length=1024)
    password_again: str = Field(max_length=1024)


class Login(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class Forgot(BaseModel):
    email: str = Field(max_length=320)


class Reset(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=1024)
    password_again: str = Field(max_length=1024)


class ChangePassword(BaseModel):
    current: str = Field(max_length=1024)
    password: str = Field(max_length=1024)
    password_again: str = Field(max_length=1024)


class ChangeUsername(BaseModel):
    current: str = Field(max_length=1024)
    username: str = Field(max_length=64)


class DeleteAccount(BaseModel):
    password: str = Field(max_length=1024)


def error(status, code, message, headers=None):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


@app.exception_handler(AccountError)
async def account_error(request: Request, exc: AccountError):
    logs.warning("account request refused", event="account_refused", code=exc.code, outcome="rejected", path=request.url.path)
    return error(exc.status, exc.code, exc.message)


@app.exception_handler(games.Refused)
async def game_refused(request: Request, exc: games.Refused):
    outcome = "timeout" if exc.status == 504 else ("error" if exc.status >= 500 else "rejected")
    logs.warning("game request refused", event=exc.code, code=exc.code, outcome=outcome, path=request.url.path)
    return error(exc.status, exc.code, exc.message, exc.headers)


@app.exception_handler(RequestValidationError)
async def bad_input(request: Request, exc: RequestValidationError):
    # Field names only: the values may be passwords.
    fields = sorted({".".join(str(p) for p in e.get("loc", ())[1:]) or "body" for e in exc.errors()})
    logs.warning("input rejected", event="input_rejected", fields=fields, outcome="rejected", path=request.url.path)
    return error(422, "bad_input", "Check the fields you sent.")


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    code = {401: "signed_out", 403: "forbidden", 404: "not_found", 429: "rate_limited"}.get(exc.status_code, "error")
    return error(exc.status_code, code, str(exc.detail), getattr(exc, "headers", None))


@app.middleware("http")
async def private_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.middleware("http")
async def request_log(request: Request, call_next):
    """One request ID per click: made here, sent to the game service, returned to the page, and
    written on every log line of every service. One access line per request; never the body."""
    request_id = "req_" + uuid.uuid4().hex[:16]
    token = tracing.current_request.set(request_id)
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-Id"] = request_id
        return response
    except Exception:
        logs.error("request crashed", exc_info=True, event="request_failed", outcome="error",
                   method=request.method, path=request.url.path)
        raise
    finally:
        if request.url.path != "/health":
            match = GAME_PATH.match(request.url.path)
            outcome = "ok" if status < 400 else ("rejected" if status < 500 else ("timeout" if status == 504 else "error"))
            level = logs.logging.INFO if status < 400 else (logs.logging.WARNING if status < 500 else logs.logging.ERROR)
            logs.log(level, f"{request.method} {request.url.path} {status}", event="request", method=request.method,
                     path=request.url.path, status=status, latency_ms=int((time.perf_counter() - started) * 1000),
                     outcome=outcome, player_id=getattr(request.state, "player_id", None),
                     game=match.group(1) if match else None, game_id=match.group(2) if match else None)
        tracing.current_request.reset(token)


def note_player(request: Request, user):
    """Log lines carry the player's Game ID (never the email)."""
    request.state.player_id = user.game_id
    logs.current_player.set(user.game_id)
    return user


def set_session(response: Response, db, user, family=None):
    response.set_cookie(
        config.ACCESS_COOKIE, security.make_access_token(user), max_age=config.ACCESS_MINUTES * 60,
        httponly=True, secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE, path="/",
    )
    response.set_cookie(
        config.REFRESH_COOKIE, security.make_refresh_token(db, user, family), max_age=config.REFRESH_DAYS * 86400,
        httponly=True, secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE, path="/",
    )


def clear_session(response: Response):
    for name in (config.ACCESS_COOKIE, config.REFRESH_COOKIE):
        response.delete_cookie(name, path="/", httponly=True, secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE)


def signed_in(request: Request, db: Session = Depends(get_db)):
    return note_player(request, security.current_player(request, db))


@app.get("/health")
def health():
    return {"status": "ok", "service": "gateway", "password_reset": mailer.reset_enabled()}


@app.post("/auth/register", status_code=201)
def register(body: Register, request: Request, response: Response, db: Session = Depends(get_db)):
    limits.take("register", security.client_ip(request))
    user = note_player(request, accounts.register(db, body.email, body.username, body.password, body.password_again))
    logs.info("player registered", event="registered", outcome="ok")
    set_session(response, db, user)
    return accounts.public(user)


@app.post("/auth/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    who = f"{security.client_ip(request)}|{body.email.strip().lower()}"
    limits.check("login", who)
    try:
        user = accounts.login(db, body.email, body.password)
    except AccountError:
        limits.hit("login", who)
        raise
    note_player(request, user)
    limits.clear("login", who)
    set_session(response, db, user)
    return accounts.public(user)


@app.post("/auth/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    limits.take("refresh", security.client_ip(request))
    try:
        user, new_refresh = security.rotate_refresh_token(db, request.cookies.get(config.REFRESH_COOKIE))
    except HTTPException:
        clear_session(response)
        raise
    response.set_cookie(
        config.ACCESS_COOKIE, security.make_access_token(user), max_age=config.ACCESS_MINUTES * 60,
        httponly=True, secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE, path="/",
    )
    response.set_cookie(
        config.REFRESH_COOKIE, new_refresh, max_age=config.REFRESH_DAYS * 86400,
        httponly=True, secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE, path="/",
    )
    return accounts.public(user)


@app.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    security.revoke_access_token(request.cookies.get(config.ACCESS_COOKIE))
    security.end_refresh_session(db, request.cookies.get(config.REFRESH_COOKIE))
    clear_session(response)
    return {"message": "You are signed out."}


@app.post("/auth/logout-all")
def logout_all(response: Response, user=Depends(signed_in), db: Session = Depends(get_db)):
    security.revoke_player(db, user)
    clear_session(response)
    return {"message": "You are signed out on every device."}


@app.post("/auth/forgot")
def forgot(body: Forgot, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    limits.take("forgot", f"{security.client_ip(request)}|{body.email.strip().lower()}")
    found = accounts.request_reset(db, body.email)
    if found:
        background.add_task(send_reset_logged, tracing.current_request.get(), *found)
    return {"message": FORGOT_REPLY}


@app.post("/auth/reset")
def reset(body: Reset, request: Request, response: Response, db: Session = Depends(get_db)):
    limits.take("forgot", f"{security.client_ip(request)}|reset")
    user = accounts.reset_password(db, body.token, body.password, body.password_again)
    security.revoke_player(db, user)
    clear_session(response)
    return {"message": "Your password has been changed. Please sign in again."}


@app.get("/me")
def me(user=Depends(signed_in)):
    return {**accounts.public(user), "tokens_left_today": limits.tokens_left(user.id)}


@app.post("/me/password")
def change_password(body: ChangePassword, response: Response, user=Depends(signed_in), db: Session = Depends(get_db)):
    accounts.change_password(db, user, body.current, body.password, body.password_again)
    security.revoke_player(db, user)
    set_session(response, db, user)
    return {"message": "Password changed. Other devices have been signed out."}


@app.post("/me/username")
def change_username(body: ChangeUsername, user=Depends(signed_in), db: Session = Depends(get_db)):
    return accounts.public(accounts.change_username(db, user, body.current, body.username))


@app.post("/me/delete")
def delete_account(body: DeleteAccount, response: Response, user=Depends(signed_in), db: Session = Depends(get_db)):
    accounts.delete_account(db, user, body.password)
    clear_session(response)
    return {"message": "Your account and data have been deleted."}


@app.get("/me/stats")
def my_stats(user=Depends(signed_in)):
    return games.stats(user)


@app.get("/leaderboard/{game}")
def leaderboard(game: str, request: Request, user=Depends(signed_in)):
    limits.take("leaderboard", user.id)
    return games.leaderboard(game, user)


@app.api_route("/games/{game}/{path:path}", methods=["GET", "POST"])
async def play(game: str, path: str, request: Request):
    with SessionLocal() as db:
        user = note_player(request, security.current_player(request, db))
    body = await request.body() if request.method == "POST" else None
    status, data, request_id = await games.forward(user, game, request.method, path, body)
    headers = {"X-Request-Id": request_id}
    if status == "stream":
        return StreamingResponse(data, media_type="application/x-ndjson", headers=headers)
    return JSONResponse(data, status_code=status, headers=headers)


def send_reset_logged(request_id, email, token):
    sent = mailer.send_reset(email, token)
    # Neither the email nor the token is logged.
    logs.log(logs.logging.INFO if sent else logs.logging.WARNING, "reset mail " + ("sent" if sent else "not sent"),
             event="reset_mail", outcome="ok" if sent else "error", request_id=request_id)
    return sent
