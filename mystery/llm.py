import time

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from arcade import export_provider_key, is_fake, langchain_provider, llm_settings, uses_reasoning_effort
from fake_model import fake_reply, fake_usage
from recorder import record
from tracing import span

GAME = "mystery"
TIMEOUT_SECONDS = 30
MAX_RETRIES = 1


class ModelFailed(Exception):
    pass


def model_name():
    return "fake" if is_fake() else llm_settings()["LLM_MODEL"]


def get_llm(step):
    if is_fake():
        return GenericFakeChatModel(messages=iter([AIMessage(content=fake_reply(GAME, step))]))
    from langchain.chat_models import init_chat_model

    settings = export_provider_key()
    chosen = langchain_provider()
    options = {"model": settings["LLM_MODEL"], "model_provider": chosen, "timeout": TIMEOUT_SECONDS, "max_retries": MAX_RETRIES}
    if chosen in ("openai", "anthropic"):
        options["stream_usage"] = True
    if settings["LLM_BASE_URL"]:
        options["base_url"] = settings["LLM_BASE_URL"]
    if uses_reasoning_effort():
        options["reasoning_effort"] = settings["LLM_REASONING_EFFORT"]
    return init_chat_model(**options)


def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") in ("text", "output_text"):
            parts.append(block.get("text", ""))
    return "".join(parts)


def stream_writer():
    try:
        from langgraph.config import get_stream_writer

        return get_stream_writer()
    except Exception:
        return None


def current_game():
    try:
        from langgraph.config import get_config

        return get_config()["configurable"]["thread_id"]
    except Exception:
        return None


def chat(step, messages):
    with span(current_game()):
        return _chat(step, messages)


def _chat(step, messages):
    started = time.time()
    name = model_name()
    write = stream_writer()
    full = None
    try:
        for chunk in get_llm(step).stream(messages):
            piece = text_of(chunk.content)
            if piece and write:
                write({"step": step, "token": piece})
            full = chunk if full is None else full + chunk
    except Exception as error:
        record(GAME, step, started, 0, 0, name, "error", MAX_RETRIES)
        raise ModelFailed(type(error).__name__) from error

    text = text_of(full.content).strip() if full is not None else ""
    if not text:
        record(GAME, step, started, 0, 0, name, "error", MAX_RETRIES)
        raise ModelFailed("empty reply")

    usage = getattr(full, "usage_metadata", None)
    if usage:
        input_tokens, output_tokens = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    else:
        input_tokens, output_tokens = fake_usage(" ".join(text_of(m.content) for m in messages), text)
    record(GAME, step, started, input_tokens, output_tokens, name)
    return text, input_tokens + output_tokens
