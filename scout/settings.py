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


def credentials() -> tuple[str, str, str]:
    names = ["OPENAI_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"]
    values = [os.getenv(name, "").strip() for name in names]
    missing = [
        name for name, value in zip(names, values)
        if not value or value.lower().startswith(("your_", "replace_", "<"))
    ]
    if missing:
        raise ConfigurationError("Set " + ", ".join(missing) + " in .env to use live data.")
    return values[0], values[1], values[2]
