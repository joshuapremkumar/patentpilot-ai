"""
utils/logger.py
---------------
Structured JSON logger — writes to logs/ directory.
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from config.settings import LOG_DIR, LOG_LEVEL


class JSONFormatter(logging.Formatter):
    """Emit log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        payload = {
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "module": record.module,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger that writes JSON to file + stderr."""
    Path(LOG_DIR).mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    if logger.handlers:
        return logger  # avoid duplicate handlers on re-import

    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))

    # File handler
    log_path = os.path.join(LOG_DIR, "patentpilot.log")
    fh = logging.FileHandler(log_path)
    fh.setFormatter(JSONFormatter())
    logger.addHandler(fh)

    # Console handler (plain text for readability)
    ch = logging.StreamHandler()
    ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(ch)

    return logger
