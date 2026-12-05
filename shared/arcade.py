import os
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
# The Player build passes every setting itself and must never read a developer's .env.
if not os.environ.get("ARCADE_NO_DOTENV"):
    load_dotenv(ROOT / ".env")

# The names in .env (left) are the ones the project uses. The older internal names
# (right) still work as a fallback, so code can keep asking for "LLM_MODEL" etc.
NAMES = {
    "LLM_MODEL": ["OPENAI_MODEL", "LLM_MODEL"],
    "LLM_API_KEY": ["OPENAI_API_KEY", "LLM_API_KEY"],
    "LLM_BASE_URL": ["OPENAI_BASE_URL", "LLM_BASE_URL"],
    "PRICE_INPUT_PER_M": ["OPENAI_PRICE_INPUT_PER_M", "PRICE_INPUT_PER_M"],
    "PRICE_OUTPUT_PER_M": ["OPENAI_PRICE_OUTPUT_PER_M", "PRICE_OUTPUT_PER_M"],
}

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
    """LLM_PROVIDER if set; otherwise 'openai' when OPENAI_API_KEY is set, else the free practice model."""
    chosen = setting("LLM_PROVIDER", "")
    if chosen:
        return chosen.lower()
    return "openai" if setting("LLM_API_KEY", "") else "fake"


def llm_settings():
    values = {name: setting(name, default) for name, default in DEFAULTS.items() if default is not None}
    values["LLM_PROVIDER"] = provider()
    if values["LLM_PROVIDER"] != "fake" and not values["LLM_API_KEY"]:
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to .env, or set LLM_PROVIDER=fake.")
    return values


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
