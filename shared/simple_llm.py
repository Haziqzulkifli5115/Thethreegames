import time

from arcade import export_provider_key, is_fake, llm_settings, model_id, uses_reasoning_effort
from fake_model import fake_reply, fake_usage
from recorder import record


def ask(game, step, instructions, text, retries=1, timeout=30):
    started = time.time()
    if is_fake():
        reply = fake_reply(game, step)
        input_tokens, output_tokens = fake_usage(instructions + text, reply)
        record(game, step, started, input_tokens, output_tokens, "fake")
        return reply

    import litellm

    settings = export_provider_key()
    options = {"model": model_id(), "timeout": timeout, "drop_params": True,
               "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": text}]}
    if settings["LLM_API_KEY"]:
        options["api_key"] = settings["LLM_API_KEY"]
    if settings["LLM_BASE_URL"]:
        options["api_base"] = settings["LLM_BASE_URL"]
    if uses_reasoning_effort():
        options["reasoning_effort"] = settings["LLM_REASONING_EFFORT"]
    last_error = None
    for attempt in range(retries + 1):
        try:
            response = litellm.completion(**options)
            usage = response.usage
            record(game, step, started, usage.prompt_tokens, usage.completion_tokens, settings["LLM_MODEL"], "ok", attempt)
            return response.choices[0].message.content
        except Exception as error:
            last_error = error
    record(game, step, started, 0, 0, settings["LLM_MODEL"], "error", retries)
    raise RuntimeError(f"Model call failed ({type(last_error).__name__}).") from last_error
