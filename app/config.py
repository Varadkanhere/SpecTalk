"""Application configuration loaded from environment and .env file."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env into os.environ if not already set."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODELS: list[str] = [
    m.strip()
    for m in os.environ.get(
        "GEMINI_MODELS",
        "gemini-3.6-flash,gemini-3.5-flash,gemini-3.5-flash-lite",
    ).split(",")
    if m.strip()
]

_db_raw = os.environ.get("DATABASE_PATH", "spectalk.db")
DATABASE_PATH: Path = (
    Path(_db_raw) if Path(_db_raw).is_absolute() else BASE_DIR / _db_raw
)
