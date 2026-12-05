
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


# Locate the root directory of the research lab
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from the root .env file
load_dotenv(BASE_DIR / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    debug: bool
    default_language: str
    log_level: str

    openai_api_key: str | None
    anthropic_api_key: str | None
    google_api_key: str | None


def load_settings() -> Settings:
    return Settings(
        app_name=os.getenv(
            "APP_NAME", "Autonomous_AI_Research_Lab"
        ),
        app_env=os.getenv("APP_ENV", "development"),
        debug=os.getenv("DEBUG", "false").lower()
        in {"1", "true", "yes", "on"},
        default_language=os.getenv("DEFAULT_LANGUAGE", "en"),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),

        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        google_api_key=os.getenv("GOOGLE_API_KEY") or None,
    )


settings = load_settings()
