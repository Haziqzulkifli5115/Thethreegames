import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import rules
import tracing as trace
from flow import CookingFlow

JOB_ID = re.compile(r"[0-9a-f]{32}")
FINISHED = {"served", "refused", "failed"}
WORKERS = 4


class OrderError(Exception):
    def __init__(self, message, status=400, code="bad_request"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def quiet_crewai():
    """CrewAI prints decorated "Flow Execution" panels to stdout, which would break the one-JSON-object-
    per-line logs. Switch them off for this job; every step is in the structured logs and the trace."""
    try:
        from crewai_core.printer import _suppress_console_output
    except ImportError:
        return None
    return _suppress_console_output, _suppress_console_output.set(True)


class Jobs:
    def __init__(self, inline=False):
        self.inline = inline
        self.lock = threading.Lock()
        self.jobs = {}
        self.cooking = {}
        self.pool = None if inline else ThreadPoolExecutor(max_workers=WORKERS)

    def start(self, owner, ingredients, allergies, servings):
        try:
            order = {
                "ingredients": rules.clean_ingredients(ingredients),
                "allergies": rules.clean_allergies(allergies),
                "servings": rules.clean_servings(servings),
            }
        except rules.BadOrder as error:
            trace.event("kitchen", "input_rejected", player=owner, reason=str(error))
            raise OrderError(str(error), 422, "bad_input")
        with self.lock:
            busy = self.cooking.get(owner)
            if busy and self.jobs[busy]["status"] not in FINISHED:
                trace.event("kitchen", "busy_rejected", trace_id=busy, player=owner)
                raise OrderError("You already have a dish cooking. Wait for it to finish.", 409, "busy")
            job_id = uuid.uuid4().hex
            self.jobs[job_id] = {
                "id": job_id, "owner": owner, "status": "queued", "order": order, "progress": ["Order received."],
                "created_at": time.time(), "state": None, "error": None,
                "request_id": trace.current_request.get(),
            }
            self.cooking[owner] = job_id
        if self.inline:
            self.run(job_id)
        else:
            self.pool.submit(self.run, job_id)
        return self.view(job_id, owner)

    def run(self, job_id):
        quiet = quiet_crewai()
        try:
            with trace.span(job_id, self.jobs[job_id].get("request_id"), self.jobs[job_id].get("owner")):
                self._run(job_id)
        finally:
            if quiet is not None:
                quiet[0].reset(quiet[1])

    def _run(self, job_id):
        job = self.jobs[job_id]
        dropped = len(job["order"]["ingredients"])
        trace.event("kitchen", "job_started", items=dropped, allergies=job["order"]["allergies"])
        job["status"] = "cooking"
        flow = CookingFlow(on_progress=job["progress"].append)
        try:
            flow.kickoff(inputs=job["order"])
            job["state"] = flow.state.model_dump()
            job["status"] = job["state"]["outcome"] or "failed"
            trace.event("kitchen", "job_finished", outcome=job["status"], attempts=job["state"].get("attempt"), best_score=job["state"].get("best_score"))
        except Exception as error:
            trace.event("kitchen", "job_failed", error=type(error).__name__, served=False)
            job["status"] = "failed"
            job["error"] = "The kitchen had a problem and nothing was served. Please try again."
            job["progress"].append("Something went wrong in the kitchen.")
        finally:
            with self.lock:
                if self.cooking.get(job["owner"]) == job_id:
                    self.cooking.pop(job["owner"], None)

    def view(self, job_id, owner):
        job = self.jobs.get(job_id) if JOB_ID.fullmatch(job_id or "") else None
        if job is None or job["owner"] != owner:
            raise OrderError("Order not found.", 404, "not_found")
        state = job["state"] or {}
        served = job["status"] == "served"
        result = None
        if job["status"] in ("served", "refused"):
            redos = max(0, state.get("attempt", 1) - 1)
            result = {"outcome": job["status"], "points": state.get("best_score", 0) if served else 0, "effort": redos}
        return {
            "id": job_id,
            "status": job["status"],
            "order": job["order"],
            "progress": list(job["progress"]),
            "set_aside": state.get("set_aside", []),
            "rounds": state.get("rounds", []),
            "recipe": state.get("recipe") if served else None,
            "nutrition": state.get("nutrition") if served else None,
            "reason": state.get("reason") or job["error"] or "",
            "result": result,
        }
