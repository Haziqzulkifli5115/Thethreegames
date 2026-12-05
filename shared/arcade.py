import os
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
# The Player build passes every setting itself and must never read a developer's .env.
if not os.environ.get("ARCADE_NO_DOTENV"):
    load_dotenv(ROOT / ".env")

# Model agnostic: the provider and model are chosen only in .env (LLM_PROVIDER, LLM_MODEL,
# LLM_API_KEY...). The older OPENAI_* names still work as a fallback for existing .env files.
NAMES = {
    "LLM_MODEL": ["LLM_MODEL", "OPENAI_MODEL"],
    "LLM_API_KEY": ["LLM_API_KEY", "OPENAI_API_KEY"],
    "LLM_BASE_URL": ["LLM_BASE_URL", "OPENAI_BASE_URL"],
    "PRICE_INPUT_PER_M": ["PRICE_INPUT_PER_M", "OPENAI_PRICE_INPUT_PER_M"],
    "PRICE_OUTPUT_PER_M": ["PRICE_OUTPUT_PER_M", "OPENAI_PRICE_OUTPUT_PER_M"],
}

# Providers the arcade knows by name. Each framework reaches them through its own
# provider-agnostic layer: LangChain init_chat_model (mystery), CrewAI and LiteLLM
# "provider/model" names (kitchen, quiz). Any other LiteLLM provider name also works.
# name in .env: (LangChain provider name, environment variables that provider's SDK reads)
PROVIDERS = {
    "openai": ("openai", ["OPENAI_API_KEY"]),
    "anthropic": ("anthropic", ["ANTHROPIC_API_KEY"]),
    "gemini": ("google_genai", ["GEMINI_API_KEY", "GOOGLE_API_KEY"]),
    "mistral": ("mistralai", ["MISTRAL_API_KEY"]),
    "groq": ("groq", ["GROQ_API_KEY"]),
    "deepseek": ("deepseek", ["DEEPSEEK_API_KEY"]),
    "xai": ("xai", ["XAI_API_KEY"]),
    "ollama": ("ollama", []),
}
NO_KEY_PROVIDERS = {"ollama", "fake"}

DEFAULTS = {
    "LLM_PROVIDER": None,  # worked out in provider()
    "LLM_MODEL": "fake",
    "LLM_API_KEY": "",
    "LLM_BASE_URL": "",
    "LLM_REASONING_EFFORT": "low",
}


def setting(name, default=None):
    """The value from the environment (.env); otherwise from the file named by <NAME>_FILE (Docker secrets)."""
    for key in NAMES.get(name, [name]):
        value = os.environ.get(key, "").strip()
        if value:
            return value
        path = os.environ.get(f"{key}_FILE", "").strip()
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                value = handle.read().strip()
            if value:
                return value
    if default is None:
        shown = NAMES.get(name, [name])[0]
        raise RuntimeError(f"{shown} is not set. Add it to .env (see .env.example).")
    return default


def provider():
    """LLM_PROVIDER if set; otherwise 'openai' when a key is set (older .env files), else the free practice model."""
    chosen = setting("LLM_PROVIDER", "")
    if chosen:
        return chosen.lower()
    return "openai" if setting("LLM_API_KEY", "") else "fake"


def llm_settings():
    values = {name: setting(name, default) for name, default in DEFAULTS.items() if default is not None}
    values["LLM_PROVIDER"] = provider()
    if values["LLM_PROVIDER"] not in NO_KEY_PROVIDERS and not values["LLM_API_KEY"]:
        raise RuntimeError("LLM_API_KEY is not set. Add it to .env, or set LLM_PROVIDER=fake.")
    if values["LLM_PROVIDER"] != "fake" and values["LLM_MODEL"] == "fake":
        raise RuntimeError("LLM_MODEL is not set. Add the model name from your provider to .env.")
    return values


def model_id():
    """The 'provider/model' name that CrewAI and LiteLLM (ADK) understand, e.g. 'anthropic/claude-x'."""
    values = llm_settings()
    model = values["LLM_MODEL"]
    return model if model.startswith(values["LLM_PROVIDER"] + "/") else f"{values['LLM_PROVIDER']}/{model}"


def langchain_provider():
    """The provider name LangChain's init_chat_model expects (e.g. gemini -> google_genai)."""
    chosen = provider()
    return PROVIDERS.get(chosen, (chosen, []))[0]


def export_provider_key():
    """Hand LLM_API_KEY to the provider's own SDK under the variable name it reads (in this process only)."""
    values = llm_settings()
    for name in PROVIDERS.get(values["LLM_PROVIDER"], ("", []))[1]:
        if values["LLM_API_KEY"]:
            os.environ[name] = values["LLM_API_KEY"]
    return values


def uses_reasoning_effort():
    """LLM_REASONING_EFFORT is an OpenAI setting; other providers are called without it."""
    return provider() == "openai" and bool(setting("LLM_REASONING_EFFORT", ""))


def is_fake():
    return provider() == "fake"


def prices():
    return float(setting("PRICE_INPUT_PER_M", "0")), float(setting("PRICE_OUTPUT_PER_M", "0"))


def database_url():
    """DATABASE_URL if set (tests use SQLite this way); otherwise PostgreSQL built from DB_* in .env."""
    url = setting("DATABASE_URL", "")
    if url:
        return url
    user = quote(setting("DB_USER", "postgres"), safe="")
    password = quote(setting("DB_PASSWORD", ""), safe="")
    host = setting("DB_HOST", "localhost")
    port = setting("DB_PORT", "5432")
    name = setting("DB_NAME", "threegames")
    login = f"{user}:{password}" if password else user
    return f"postgresql+psycopg://{login}@{host}:{port}/{name}"
