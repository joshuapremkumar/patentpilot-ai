"""
research/orchestrator.py
------------------------
Unified multi-source patent retrieval orchestrator.

This module is the sole entry point for the research layer.  It is strictly
decoupled from agent execution logic: it calls the PatentWebAgent methods and
normalises their output into a single consistent schema enriched with metadata.

Public interface:
    retrieve_patents(query, sources) -> RetrievalResult

The analysis layer consumes RetrievalResult exclusively — it never touches
raw agent output.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from agents.web_agent import PatentResult, PatentWebAgent
from utils.helpers import clean_whitespace, truncate
from utils.logger import get_logger

logger = get_logger(__name__)

# ── Source registry ────────────────────────────────────────────────────────────

# Maps UI-facing source label → (internal_key, agent_method_name, base_weight)
# base_weight reflects typical recall quality for patent research purposes.
_SOURCE_REGISTRY: dict[str, tuple[str, str, float]] = {
    "Google Patents": ("google_patents", "search_google_patents", 1.0),
    "WIPO":           ("wipo",           "search_wipo",           0.95),
    "USPTO":          ("uspto",          "search_uspto",          0.90),
}

ALL_SOURCES = list(_SOURCE_REGISTRY.keys())


# ── Normalised Schema ──────────────────────────────────────────────────────────


@dataclass
class NormalizedPatent:
    """
    Unified patent record produced by the research layer.

    Every field uses consistent naming regardless of source.
    Metadata fields (source, relevance_score, retrieval_rank) are always
    populated by the orchestrator — never by the agent.
    """

    # Core bibliographic fields
    title: str
    abstract: str
    link: str
    patent_id: str
    publication_number: str
    filing_date: str
    publication_date: str
    assignee: str
    inventors: list[str]

    # Metadata tags
    source: str           # google_patents | wipo | uspto
    source_label: str     # Human-readable label, e.g. "Google Patents"
    retrieval_rank: int   # 1-based position returned by the source (lower = more relevant)
    relevance_score: float  # Heuristic 0.0–1.0 based on rank + source weight

    # Provenance
    retrieved_at: str = ""   # ISO timestamp

    def to_dict(self) -> dict[str, Any]:
        return {
            "title":             self.title,
            "abstract":          self.abstract,
            "link":              self.link,
            "patent_id":         self.patent_id,
            "publication_number": self.publication_number,
            "filing_date":       self.filing_date,
            "publication_date":  self.publication_date,
            "assignee":          self.assignee,
            "inventors":         self.inventors,
            "source":            self.source,
            "source_label":      self.source_label,
            "retrieval_rank":    self.retrieval_rank,
            "relevance_score":   round(self.relevance_score, 4),
            "retrieved_at":      self.retrieved_at,
        }


# ── Retrieval Result ───────────────────────────────────────────────────────────


@dataclass
class RetrievalResult:
    """
    Container for all patents retrieved across sources plus run metadata.
    """

    patents: list[NormalizedPatent]
    sources_attempted: list[str]
    sources_succeeded: list[str]
    sources_failed: list[str]
    total_raw: int          # before deduplication
    total_unique: int       # after deduplication
    elapsed_seconds: float

    @property
    def success(self) -> bool:
        return len(self.patents) > 0

    def patents_by_source(self) -> dict[str, list[NormalizedPatent]]:
        result: dict[str, list[NormalizedPatent]] = {}
        for p in self.patents:
            result.setdefault(p.source, []).append(p)
        return result

    def as_dicts(self) -> list[dict[str, Any]]:
        return [p.to_dict() for p in self.patents]


# ── Orchestrator ───────────────────────────────────────────────────────────────


def retrieve_patents(
    query: str,
    sources: list[str] | None = None,
) -> RetrievalResult:
    """
    Orchestrate multi-source patent retrieval and return normalised results.

    This function:
      1. Resolves which sources to query (defaults to all three)
      2. Calls the TinyFish web agent for each source independently
      3. Handles per-source failures gracefully (logs error, continues)
      4. Normalises all raw PatentResult objects into NormalizedPatent records
      5. Tags every record with source, source_label, retrieval_rank,
         and a heuristic relevance_score
      6. Deduplicates across sources by patent_id
      7. Returns a RetrievalResult with full run metadata

    Args:
        query:   Plain-text invention description or keyword string.
        sources: List of source labels to query. Defaults to all three.
                 Valid values: "Google Patents", "WIPO", "USPTO"

    Returns:
        RetrievalResult with normalised, deduplicated patents.
    """
    if not query or not query.strip():
        raise ValueError("Patent search query must not be empty.")

    sources = sources or ALL_SOURCES
    invalid = [s for s in sources if s not in _SOURCE_REGISTRY]
    if invalid:
        raise ValueError(f"Unknown source(s): {invalid}. Valid: {ALL_SOURCES}")

    logger.info("=" * 70)
    logger.info("[Orchestrator] Patent retrieval started")
    logger.info("[Orchestrator] Query   : %s", query)
    logger.info("[Orchestrator] Sources : %s", sources)
    logger.info("=" * 70)

    agent = PatentWebAgent()
    run_start = time.monotonic()

    attempted: list[str] = []
    succeeded: list[str] = []
    failed: list[str] = []
    all_raw: list[NormalizedPatent] = []

    for source_label in sources:
        source_key, method_name, base_weight = _SOURCE_REGISTRY[source_label]
        attempted.append(source_label)

        logger.info("[Orchestrator] ── Querying %s ──", source_label)
        t0 = time.monotonic()

        try:
            method = getattr(agent, method_name)
            raw_results: list[PatentResult] = method(query)
            elapsed = time.monotonic() - t0

            normalised = _normalize_source_results(
                raw_results,
                source_key=source_key,
                source_label=source_label,
                base_weight=base_weight,
            )
            all_raw.extend(normalised)
            succeeded.append(source_label)

            logger.info(
                "[Orchestrator] ✓ %s | raw=%d | normalised=%d | elapsed=%.1fs",
                source_label, len(raw_results), len(normalised), elapsed,
            )

        except TimeoutError as exc:
            elapsed = time.monotonic() - t0
            failed.append(source_label)
            logger.error(
                "[Orchestrator] ✗ %s TIMED OUT after %.1fs: %s",
                source_label, elapsed, exc,
            )

        except RuntimeError as exc:
            elapsed = time.monotonic() - t0
            failed.append(source_label)
            logger.error(
                "[Orchestrator] ✗ %s FAILED after %.1fs: %s",
                source_label, elapsed, exc,
            )

        except Exception as exc:  # noqa: BLE001
            elapsed = time.monotonic() - t0
            failed.append(source_label)
            logger.error(
                "[Orchestrator] ✗ %s UNEXPECTED ERROR after %.1fs: %s",
                source_label, elapsed, exc, exc_info=True,
            )

    total_raw = len(all_raw)

    # Deduplicate across sources — keep highest relevance_score when collision
    unique_patents = _deduplicate(all_raw)

    total_elapsed = time.monotonic() - run_start

    logger.info(
        "[Orchestrator] Complete | attempted=%d | succeeded=%d | failed=%d | "
        "raw=%d | unique=%d | elapsed=%.1fs",
        len(attempted), len(succeeded), len(failed),
        total_raw, len(unique_patents), total_elapsed,
    )

    return RetrievalResult(
        patents=unique_patents,
        sources_attempted=attempted,
        sources_succeeded=succeeded,
        sources_failed=failed,
        total_raw=total_raw,
        total_unique=len(unique_patents),
        elapsed_seconds=round(total_elapsed, 2),
    )


# ── Normalisation ──────────────────────────────────────────────────────────────


def _normalize_source_results(
    raw: list[PatentResult],
    source_key: str,
    source_label: str,
    base_weight: float,
) -> list[NormalizedPatent]:
    """
    Convert a list of raw PatentResult objects into NormalizedPatent records.

    Relevance score is computed as:
        relevance_score = base_weight × position_decay
    where position_decay = 1 / sqrt(rank) to favour top results.
    """
    import math
    from datetime import datetime, timezone

    retrieved_at = datetime.now(tz=timezone.utc).isoformat()
    normalised: list[NormalizedPatent] = []

    for rank, patent in enumerate(raw, start=1):
        # Position-decay relevance heuristic: rank-1 gets full weight,
        # each successive result decays by 1/sqrt(rank).
        position_decay = 1.0 / math.sqrt(rank)
        relevance_score = round(base_weight * position_decay, 4)

        normalised.append(
            NormalizedPatent(
                title=clean_whitespace(patent.title or "Untitled"),
                abstract=truncate(clean_whitespace(patent.abstract or ""), 600),
                link=(patent.link or "").strip(),
                patent_id=(patent.patent_id or "").strip(),
                publication_number=(patent.publication_number or "").strip(),
                filing_date=(patent.filing_date or "").strip(),
                publication_date=(patent.publication_date or "").strip(),
                assignee=clean_whitespace(patent.assignee or ""),
                inventors=_normalize_inventors(patent.inventors),
                source=source_key,
                source_label=source_label,
                retrieval_rank=rank,
                relevance_score=relevance_score,
                retrieved_at=retrieved_at,
            )
        )

    return normalised


def _normalize_inventors(raw: list[str] | str | None) -> list[str]:
    """Coerce inventors field to a clean list of strings."""
    if raw is None:
        return []
    if isinstance(raw, list):
        return [clean_whitespace(str(i)) for i in raw if str(i).strip()]
    if isinstance(raw, str):
        return [i.strip() for i in raw.split(",") if i.strip()]
    return []


def _deduplicate(patents: list[NormalizedPatent]) -> list[NormalizedPatent]:
    """
    Deduplicate patents by patent_id across sources.

    When the same patent appears in multiple sources, retain the copy with the
    highest relevance_score (typically the one ranked highest in the primary
    source).
    """
    seen: dict[str, NormalizedPatent] = {}
    no_id: list[NormalizedPatent] = []

    for patent in patents:
        pid = patent.patent_id or patent.publication_number or ""
        if not pid:
            # Cannot deduplicate without an ID — keep all
            no_id.append(patent)
            continue

        pid_lower = pid.lower()
        if pid_lower not in seen:
            seen[pid_lower] = patent
        else:
            # Keep the record with the higher relevance_score
            if patent.relevance_score > seen[pid_lower].relevance_score:
                seen[pid_lower] = patent

    unique = list(seen.values()) + no_id
    # Sort: descending relevance_score
    unique.sort(key=lambda p: p.relevance_score, reverse=True)
    return unique
