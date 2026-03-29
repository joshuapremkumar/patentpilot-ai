"""
research/wipo.py
----------------
WIPO PatentScope source adapter.
"""

from agents.web_agent import PatentResult, PatentWebAgent
from utils.logger import get_logger

logger = get_logger(__name__)

_agent = PatentWebAgent()


def search(query: str) -> list[PatentResult]:
    """
    Search WIPO PatentScope for the given query.

    Args:
        query: Plain-text invention description or keyword set.

    Returns:
        List of PatentResult objects from WIPO.
    """
    logger.info("[WIPO] Searching for: %s", query)
    try:
        results = _agent.search_wipo(query)
        logger.info("[WIPO] Returned %d results", len(results))
        return results
    except Exception as exc:  # noqa: BLE001
        logger.error("[WIPO] Search failed: %s", exc)
        return []
