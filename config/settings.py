"""
config/settings.py
------------------
Centralised configuration loaded from environment variables.
Compatible with both .env (local) and Streamlit Cloud Secrets.
"""

import os
from dotenv import load_dotenv

# Load .env for local development; no-op on Streamlit Cloud
load_dotenv()


def _require(key: str) -> str:
    """Return env var value or raise a clear error."""
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{key}' is not set. "
            "Check your .env file or Streamlit Cloud Secrets."
        )
    return value


# ── TinyFish Web Agent ─────────────────────────────────────────────────────────
TINYFISH_API_KEY: str = _require("TINYFISH_API_KEY")
TINYFISH_BASE_URL: str = os.getenv(
    "TINYFISH_BASE_URL", "https://api.tinyfish.io/v1"
)
TINYFISH_TIMEOUT: int = int(os.getenv("TINYFISH_TIMEOUT", "300"))

# ── AI Analysis (OpenAI-compatible endpoint) ──────────────────────────────────
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4o-mini")

# ── Patent Search Settings ────────────────────────────────────────────────────
MAX_RESULTS_PER_SOURCE: int = int(os.getenv("MAX_RESULTS_PER_SOURCE", "5"))
SEARCH_TIMEOUT: int = int(os.getenv("SEARCH_TIMEOUT", "60"))

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_DIR: str = os.path.join(os.path.dirname(__file__), "..", "logs")
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
