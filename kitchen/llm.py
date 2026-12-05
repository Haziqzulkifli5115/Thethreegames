from arcade import is_fake, llm_settings

TIMEOUT_SECONDS = 60


def model_name():
    return "fake" if is_fake() else llm_settings()["LLM_MODEL"]


def get_llm():
    from crewai import LLM

    settings = llm_settings()
    options = {"model": f"openai/{settings['LLM_MODEL']}", "api_key": settings["LLM_API_KEY"], "timeout": TIMEOUT_SECONDS}
    if settings["LLM_BASE_URL"]:
        options["base_url"] = settings["LLM_BASE_URL"]
    if settings["LLM_REASONING_EFFORT"]:
        options["reasoning_effort"] = settings["LLM_REASONING_EFFORT"]
    try:
        return LLM(**options)
    except TypeError:
        options.pop("reasoning_effort", None)
        return LLM(**options)
