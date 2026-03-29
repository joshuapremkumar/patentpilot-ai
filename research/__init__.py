"""
research/
---------
Multi-source patent retrieval layer.

Primary entry point:
    from research import retrieve_patents, RetrievalResult, NormalizedPatent

Individual source adapters (google_patents, wipo, uspto) remain available
for isolated use, but the orchestrator should be preferred for all
production workflows.
"""
from .orchestrator import retrieve_patents, RetrievalResult, NormalizedPatent, ALL_SOURCES
from .google_patents import search as search_google
from .wipo import search as search_wipo
from .uspto import search as search_uspto

__all__ = [
    "retrieve_patents",
    "RetrievalResult",
    "NormalizedPatent",
    "ALL_SOURCES",
    "search_google",
    "search_wipo",
    "search_uspto",
]
