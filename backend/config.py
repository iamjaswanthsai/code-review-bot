"""
Configuration for the AI Code Review Bot.
"""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).parent.parent
load_dotenv(PROJECT_ROOT / ".env")


class Settings:
    # --- GitHub ---
    GITHUB_APP_ID: str = os.getenv("GITHUB_APP_ID", "")
    GITHUB_PRIVATE_KEY_PATH: str = os.getenv("GITHUB_PRIVATE_KEY_PATH", "")
    GITHUB_WEBHOOK_SECRET: str = os.getenv("GITHUB_WEBHOOK_SECRET", "")
    GITHUB_TOKEN: str = os.getenv("GITHUB_TOKEN", "")

    # --- AI ---
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-1.5-pro")

    # --- Server ---
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8001"))

    # --- Review ---
    MAX_FILES_PER_REVIEW: int = int(os.getenv("MAX_FILES_PER_REVIEW", "20"))
    MAX_DIFF_SIZE_CHARS: int = int(os.getenv("MAX_DIFF_SIZE_CHARS", "100000"))
    REVIEW_STYLE: str = os.getenv("REVIEW_STYLE", "thorough")

    # --- Paths ---
    DB_PATH: Path = PROJECT_ROOT / "data" / "reviews.db"
    PROMPTS_DIR: Path = PROJECT_ROOT / "backend" / "prompts"

    def __init__(self):
        self.DB_PATH.parent.mkdir(parents=True, exist_ok=True)

        if not self.GEMINI_API_KEY:
            print("⚠️  WARNING: GEMINI_API_KEY not set.")
        if not self.GITHUB_TOKEN and not self.GITHUB_APP_ID:
            print("⚠️  WARNING: No GitHub credentials configured. Set GITHUB_TOKEN or GITHUB_APP_ID.")


settings = Settings()
