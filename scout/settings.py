import os
from pathlib import Path

from dotenv import load_dotenv

from scout.models import Mode

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


class ConfigurationError(ValueError):
    pass


def default_mode() -> Mode:
    return "live" if os.getenv("SCOUT_MODE") == "live" else "demo"


def provider() -> str:
    name = os.getenv("SCOUT_PROVIDER", "gemini").strip().lower()
    if name not in {"gemini", "openai"}:
        raise ConfigurationError("Set SCOUT_PROVIDER to gemini or openai.")
    return name


def call_limit() -> int:
    value = os.getenv("ADZUNA_MAX_CALLS", "3")
    if not value.isdecimal() or len(value) > 2 or not 1 <= int(value) <= 24:
        raise ConfigurationError("ADZUNA_MAX_CALLS must be between 1 and 24.")
    return int(value)


def credentials() -> tuple[str, str, str]:
    call_limit()
    names = [provider().upper() + "_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"]
    values = [os.getenv(name, "").strip() for name in names]
    missing = [
        name for name, value in zip(names, values)
        if not value or value.lower().startswith(("your_", "replace_", "<"))
    ]
    if missing:
        raise ConfigurationError("Set " + ", ".join(missing) + " in .env to use live data.")
    return values[0], values[1], values[2]
