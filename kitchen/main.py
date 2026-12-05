import os
import sys
from pathlib import Path

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

import rules
from jobs import Jobs, OrderError
import logs
import tracing as trace
from service import from_gateway, model_calls, request_context

app = FastAPI(title="Fridge Wars", docs_url=None, redoc_url=None, openapi_url=None)
jobs = Jobs()


class Order(BaseModel):
    ingredients: list[str] = Field(max_length=rules.MAX_ITEMS_TYPED)
    allergies: list[str] = Field(default_factory=list, max_length=len(rules.ALLERGENS))
    servings: int = 2


def error(status, code, message):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(OrderError)
async def order_error(request: Request, exc: OrderError):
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
logs.setup("kitchen")


@app.middleware("http")
async def private_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health")
def health():
    return {"status": "ok", "service": "kitchen"}


@app.get("/allergens")
def allergens(player: str = Depends(from_gateway)):
    return {"allergens": list(rules.ALLERGENS), "pass_score": rules.PASS_SCORE, "max_redos": rules.MAX_ATTEMPTS - 1}


@app.post("/orders", status_code=202)
def new_order(body: Order, player: str = Depends(from_gateway)):
    return jobs.start(player, body.ingredients, body.allergies, body.servings)


@app.get("/orders/{job_id}")
def get_order(job_id: str, player: str = Depends(from_gateway)):
    return jobs.view(job_id, player)
