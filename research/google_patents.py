"""
research/google_patents.py
---------------------------
Google Patents source adapter.
"""

from agents.web_agent import PatentResult, PatentWebAgent
from utils.logger import get_logger

logger = get_logger(__name__)

_agent = PatentWebAgent()


def search(query: str) -> list[PatentResult]:
    """
    Search Google Patents for the given query.

    Args:
        query: Plain-text invention description or keyword set.

    Returns:
        List of PatentResult objects from Google Patents.
    """
    logger.info("[Google Patents] Searching for: %s", query)
    try:
        results = _agent.search_google_patents(query)
        logger.info("[Google Patents] Returned %d results", len(results))
        return results
    except Exception as exc:  # noqa: BLE001
        logger.error("[Google Patents] Search failed: %s", exc)
        return []
