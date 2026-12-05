import asyncio
import json
import time
import uuid

from pydantic import BaseModel

import llm
from arcade import is_fake
from fake_model import FAKE_ANSWERS, fake_question, fake_reply, fake_usage
from models import Answer, FactCheck, HostLine, Question
from recorder import record

GAME = "quiz"
SHAPES = {"fact_checker": FactCheck, "host": HostLine, "rookie": Answer, "professor": Answer, "joker": Answer}
FAKE_STEPS = {"fact_checker": "fact_check", "host": "host", "rookie": "answer", "professor": "answer", "joker": "answer"}


class ModelFailed(Exception):
    pass


def public_text(view):
    lines = [f"Question: {view['question']}", "Options:"]
    lines += [f"{number}. {option}" for number, option in enumerate(view["options"])]
    return "\n".join(lines)


def extract_json(value):
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    text = str(value or "")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in reply")
    return json.loads(text[start:end + 1])


def text_of(event):
    content = getattr(event, "content", None)
    parts = getattr(content, "parts", None) or []
    return "".join(getattr(part, "text", None) or "" for part in parts)


async def run_agent(root, message):
    from google.adk.apps import App
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    app = App(name=f"quiz_{root.name}", root_agent=root)
    runner = InMemoryRunner(app=app)
    session = await runner.session_service.create_session(app_name=app.name, user_id="quiz", session_id=uuid.uuid4().hex)
    events = []
    async for event in runner.run_async(
        user_id="quiz",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=message)]),
    ):
        events.append(event)
    return events


def usage_by_author(events):
    usage = {}
    for event in events:
        meta = getattr(event, "usage_metadata", None)
        if meta is None:
            continue
        author = getattr(event, "author", "") or "unknown"
        used = usage.setdefault(author, [0, 0])
        used[0] += getattr(meta, "prompt_token_count", 0) or 0
        used[1] += getattr(meta, "candidates_token_count", 0) or 0
    return usage


def outputs_by_author(events, names):
    found = {}
    for event in events:
        output = getattr(event, "output", None)
        if isinstance(output, dict) and set(output) & set(names):
            for name in names:
                if name in output:
                    found[name] = output[name]
        author = getattr(event, "author", None)
        if author in names:
            text = text_of(event)
            if output is not None and not isinstance(output, dict):
                found.setdefault(author, output)
            elif text.strip():
                found.setdefault(author, text)
    return found


def fake_call(step, shape, prompt):
    started = time.time()
    text = fake_reply(GAME, step)
    input_tokens, output_tokens = fake_usage(prompt, text)
    record(GAME, step, started, input_tokens, output_tokens, "fake")
    return shape.model_validate_json(text)


def write_question(topic, already_asked=()):
    message = f"Topic: {topic}\nAlready asked: " + ("; ".join(already_asked) if already_asked else "none")
    if is_fake():
        if fake_reply(GAME, "question") != FAKE_ANSWERS[GAME]["question"]:
            return fake_call("question", Question, message)  # a test swapped the practice answer
        started = time.time()
        text = fake_question(already_asked)
        record(GAME, "question", started, *fake_usage(message, text), "fake")
        return Question.model_validate_json(text)
    from quiz_agents.agent import question_writer

    started = time.time()
    try:
        events = asyncio.run(run_agent(question_writer(), message))
        raw = outputs_by_author(events, ["question_writer"]).get("question_writer")
        question = Question.model_validate(extract_json(raw))
    except Exception as error:
        record(GAME, "question", started, 0, 0, llm.model_name(), "error")
        raise ModelFailed(type(error).__name__) from error
    used = usage_by_author(events).get("question_writer", [0, 0])
    record(GAME, "question", started, used[0], used[1], llm.model_name())
    return question


def ask_panel(view):
    message = public_text(view)
    if is_fake():
        return {name: fake_call(FAKE_STEPS[name], shape, message) for name, shape in SHAPES.items()}
    from quiz_agents.agent import panel

    started = time.time()
    try:
        events = asyncio.run(run_agent(panel(), message))
    except Exception as error:
        record(GAME, "panel", started, 0, 0, llm.model_name(), "error")
        raise ModelFailed(type(error).__name__) from error
    ended = time.time()
    raw = outputs_by_author(events, list(SHAPES))
    usage = usage_by_author(events)
    results = {}
    for name, shape in SHAPES.items():
        used = usage.get(name, [0, 0])
        try:
            results[name] = shape.model_validate(extract_json(raw.get(name)))
            record(GAME, f"panel_{name}", started, used[0], used[1], llm.model_name(), "ok", ended=ended)
        except Exception:
            record(GAME, f"panel_{name}", started, used[0], used[1], llm.model_name(), "rejected", ended=ended)
    return results
