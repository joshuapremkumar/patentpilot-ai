"""
utils/helpers.py
----------------
Shared utility functions across the project.
"""

import re
from typing import Any
from urllib.parse import quote_plus


def slugify_query(query: str) -> str:
    """Convert a free-text query into a URL-safe search string."""
    return quote_plus(query.strip().lower())


def truncate(text: str, max_chars: int = 400) -> str:
    """Truncate text to max_chars, appending '…' if clipped."""
    if not text:
        return ""
    text = text.strip()
    return text if len(text) <= max_chars else text[:max_chars].rstrip() + "…"


def clean_whitespace(text: str) -> str:
    """Collapse multiple spaces/newlines into a single space."""
    return re.sub(r"\s+", " ", text).strip()


def safe_get(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """Safely traverse nested dicts without KeyError."""
    for key in keys:
        if not isinstance(data, dict):
            return default
        data = data.get(key, default)
    return data


def deduplicate_patents(patents: list[dict]) -> list[dict]:
    """
    Remove duplicate patent entries by patent_id.
    Preserves first occurrence and source diversity.
    """
    seen: set[str] = set()
    unique: list[dict] = []
    for p in patents:
        pid = p.get("patent_id") or p.get("link", "")
        if pid and pid not in seen:
            seen.add(pid)
            unique.append(p)
        elif not pid:
            unique.append(p)  # keep entries without IDs (e.g. WIPO)
    return unique
