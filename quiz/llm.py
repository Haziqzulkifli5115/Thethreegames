from arcade import is_fake, llm_settings

TIMEOUT_SECONDS = 30


def model_name():
    return "fake" if is_fake() else llm_settings()["LLM_MODEL"]


def get_model():
    import litellm
    from google.adk.models.lite_llm import LiteLlm

    litellm.drop_params = True
    settings = llm_settings()
    options = {"model": f"openai/{settings['LLM_MODEL']}", "api_key": settings["LLM_API_KEY"], "timeout": TIMEOUT_SECONDS}
    if settings["LLM_BASE_URL"]:
        options["api_base"] = settings["LLM_BASE_URL"]
    # Same as the other two games. Without it every call reasoned at the model's default effort,
    # and reasoning is billed as output tokens (cost report 2026-12-04, "Change tested").
    if settings["LLM_REASONING_EFFORT"]:
        options["reasoning_effort"] = settings["LLM_REASONING_EFFORT"]
    return LiteLlm(**options)
