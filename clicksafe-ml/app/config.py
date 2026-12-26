"""Settings, read from environment variables or clicksafe-ml/.env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _flag(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


def _path(name: str, default: str) -> Path:
    path = Path(os.getenv(name) or default)
    return path if path.is_absolute() else ROOT / path


def _list(name: str, default: str) -> list[str]:
    return [item.strip() for item in (os.getenv(name) or default).split(",") if item.strip()]


@dataclass
class Settings:
    """Every tunable value in one place. See .env.example for documentation."""

    models_dir: Path = field(default_factory=lambda: _path("MODELS_DIR", "models"))
    data_dir: Path = field(default_factory=lambda: _path("DATA_DIR", "data"))
    frontend_dir: Path = field(default_factory=lambda: _path("FRONTEND_DIR", "../frontend/dist"))
    database_path: Path = field(default_factory=lambda: _path("DATABASE_PATH", "clicksafe.db"))
    embedding_model: str = field(default_factory=lambda: os.getenv("EMBEDDING_MODEL") or "all-MiniLM-L6-v2")

    cors_origins: list[str] = field(default_factory=lambda: _list("CORS_ORIGINS", "http://localhost:3000"))
    firebase_project_id: str = field(default_factory=lambda: os.getenv("FIREBASE_PROJECT_ID", ""))
    demo_mode: bool = field(default_factory=lambda: _flag("DEMO_MODE", False))
    free_analyses: int = field(default_factory=lambda: _int("FREE_ANALYSES", 3))
    rate_limit_per_minute: int = field(default_factory=lambda: _int("RATE_LIMIT_PER_MINUTE", 30))
    scan_limit_per_minute: int = field(default_factory=lambda: _int("SCAN_LIMIT_PER_MINUTE", 6))

    risk_display_cap: int = field(default_factory=lambda: _int("RISK_DISPLAY_CAP", 97))
    min_words: int = field(default_factory=lambda: _int("MIN_WORDS", 15))

    gmail_credentials_path: Path = field(
        default_factory=lambda: _path("GMAIL_CREDENTIALS_PATH", "credentials.json")
    )
    gmail_token_dir: Path = field(default_factory=lambda: _path("GMAIL_TOKEN_DIR", "tokens"))
    gmail_redirect_uri: str = field(
        default_factory=lambda: os.getenv("GMAIL_REDIRECT_URI") or "http://localhost:8000"
    )

    ollama_enabled: bool = field(default_factory=lambda: _flag("OLLAMA_ENABLED", False))
    ollama_host: str = field(default_factory=lambda: os.getenv("OLLAMA_HOST_URL") or "http://localhost:11434")
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL") or "phi3.5")
    ollama_timeout: int = field(default_factory=lambda: _int("OLLAMA_TIMEOUT", 20))


settings = Settings()

MAX_SUBJECT = 1_000
MAX_ADDRESS = 500
MAX_BODY = 100_000
MAX_REQUEST_BYTES = 1_000_000
