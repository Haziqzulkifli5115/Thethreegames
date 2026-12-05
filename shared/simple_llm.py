import time

from arcade import is_fake, llm_settings
from fake_model import fake_reply, fake_usage
from recorder import record


def ask(game, step, instructions, text, retries=1, timeout=30):
    started = time.time()
    if is_fake():
        reply = fake_reply(game, step)
        input_tokens, output_tokens = fake_usage(instructions + text, reply)
        record(game, step, started, input_tokens, output_tokens, "fake")
        return reply

    from openai import OpenAI

    settings = llm_settings()
    client = OpenAI(
        api_key=settings["LLM_API_KEY"],
        base_url=settings["LLM_BASE_URL"] or None,
        timeout=timeout,
        max_retries=0,
    )
    last_error = None
    for attempt in range(retries + 1):
        try:
            response = client.responses.create(
                model=settings["LLM_MODEL"],
                instructions=instructions,
                input=text,
                reasoning={"effort": settings["LLM_REASONING_EFFORT"]},
            )
            usage = response.usage
            record(game, step, started, usage.input_tokens, usage.output_tokens, settings["LLM_MODEL"], "ok", attempt)
            return response.output_text
        except Exception as error:
            last_error = error
    record(game, step, started, 0, 0, settings["LLM_MODEL"], "error", retries)
    raise RuntimeError(f"Model call failed ({type(last_error).__name__}).") from last_error
