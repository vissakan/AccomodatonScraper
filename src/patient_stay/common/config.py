"""Configuration and workspace paths."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")

SEEDS_DIR = ROOT_DIR / "seeds"
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
OUTPUT_DIR = ROOT_DIR / "output"
DB_PATH = DATA_DIR / "accommodations.db"
SCHEMA_PATH = ROOT_DIR / "db" / "schema.sql"

BOT_CONTACT_EMAIL = os.getenv("BOT_CONTACT_EMAIL", "research@example.com")
USER_AGENT = f"PatientStayResearchBot/1.0 (contact: {BOT_CONTACT_EMAIL})"

MIN_DELAY_SEC = float(os.getenv("MIN_DELAY_SEC", "2.0"))
MAX_DELAY_SEC = float(os.getenv("MAX_DELAY_SEC", "3.5"))

SHEETS_WEBHOOK_URL = os.getenv("SHEETS_WEBHOOK_URL", "").strip()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
