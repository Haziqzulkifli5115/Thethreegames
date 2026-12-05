from arcade import export_provider_key, is_fake, llm_settings, model_id, uses_reasoning_effort

TIMEOUT_SECONDS = 60


def model_name():
    return "fake" if is_fake() else llm_settings()["LLM_MODEL"]


def get_llm():
    from crewai import LLM

    settings = export_provider_key()
    options = {"model": model_id(), "timeout": TIMEOUT_SECONDS}
    if settings["LLM_API_KEY"]:
        options["api_key"] = settings["LLM_API_KEY"]
    if settings["LLM_BASE_URL"]:
        options["base_url"] = settings["LLM_BASE_URL"]
    if uses_reasoning_effort():
        options["reasoning_effort"] = settings["LLM_REASONING_EFFORT"]
    try:
        return LLM(**options)
    except TypeError:
        options.pop("reasoning_effort", None)
        return LLM(**options)
