"""
research/uspto.py
-----------------
USPTO source adapter.
"""

from agents.web_agent import PatentResult, PatentWebAgent
from utils.logger import get_logger

logger = get_logger(__name__)

_agent = PatentWebAgent()


def search(query: str) -> list[PatentResult]:
    """
    Search USPTO for the given query.

    Args:
        query: Plain-text invention description or keyword set.

    Returns:
        List of PatentResult objects from USPTO.
    """
    logger.info("[USPTO] Searching for: %s", query)
    try:
        results = _agent.search_uspto(query)
        logger.info("[USPTO] Returned %d results", len(results))
        return results
    except Exception as exc:  # noqa: BLE001
        logger.error("[USPTO] Search failed: %s", exc)
        return []
