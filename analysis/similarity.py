"""
analysis/similarity.py
-----------------------
Semantic similarity analysis between an invention disclosure and retrieved
patent prior art.

For each patent the module produces:
  • similarity_score      float 0.0–1.0  (0 = no overlap, 1 = identical)
  • overlapping_concepts  list[str]      specific technical concepts shared
  • differentiators       list[str]      aspects that distinguish the invention
  • claim_proximity       str            HIGH | MEDIUM | LOW | MINIMAL
  • analysis_note         str            one-sentence professional summary

The output is appended to each patent dict and consumed by risk_analyzer.py.
"""

from __future__ import annotations

import json
from typing import Any

import openai

from config.settings import AI_MODEL, OPENAI_API_KEY
from utils.logger import get_logger

logger = get_logger(__name__)

# ── AI client (lazy singleton) ─────────────────────────────────────────────────

_client: openai.OpenAI | None = openai.OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# ── Prompts ────────────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """\
You are a senior patent examiner with 20 years of experience at the USPTO.
Your task is to perform a rigorous technical comparison between a disclosed
invention and an existing patent.

Evaluation criteria:
1. Structural and functional similarity of core claims
2. Overlap in technical methods, materials, or processes
3. Common application domains and use cases
4. Equivalent or interchangeable components

Be precise and objective. Use patent examination terminology.
Return ONLY valid JSON — no markdown, no preamble, no explanation outside the JSON object.\
"""

_USER_TEMPLATE = """\
INVENTION DISCLOSURE
--------------------
{idea}

PRIOR ART PATENT
----------------
Title     : {title}
Patent ID : {patent_id}
Assignee  : {assignee}
Filed     : {filing_date}

Abstract:
{abstract}

ANALYSIS REQUEST
----------------
Produce a JSON object with these exact keys:

{{
  "similarity_score": <float, 0.0 to 1.0 — where 1.0 means the patent fully
                       anticipates the invention and 0.0 means no technical
                       overlap whatsoever>,

  "overlapping_concepts": [
    "<specific technical concept, method, or structural element shared by both>",
    ...  (list every material overlap, minimum 1 if any exist)
  ],

  "differentiators": [
    "<specific technical aspect of the invention NOT present in this patent>",
    ...  (list genuine points of novelty, minimum 1)
  ],

  "claim_proximity": "<HIGH | MEDIUM | LOW | MINIMAL — how closely the invention
                       maps to the patent's independent claims>",

  "analysis_note": "<single professional sentence summarising the examiner's
                    overall finding — cite the most relevant claim or element>"
}}
"""


# ── Public API ─────────────────────────────────────────────────────────────────


def score_similarity(
    idea: str,
    patents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Compute similarity between the invention idea and each retrieved patent.

    Args:
        idea:    Full invention disclosure text.
        patents: List of normalised patent dicts (from NormalizedPatent.to_dict()).

    Returns:
        Same list with similarity fields appended, sorted by descending
        similarity_score.  Patents where analysis fails receive conservative
        defaults rather than being dropped.
    """
    if not patents:
        logger.warning("[Similarity] No patents provided — returning empty list.")
        return []

    if not _client:
        logger.warning(
            "[Similarity] OPENAI_API_KEY not configured — returning stub scores. "
            "Set OPENAI_API_KEY to enable AI-powered analysis."
        )
        return _stub_scores(patents)

    logger.info("[Similarity] Scoring %d patents against invention idea.", len(patents))
    scored: list[dict[str, Any]] = []

    for i, patent in enumerate(patents, start=1):
        title = patent.get("title", "Untitled")
        logger.info(
            "[Similarity] Analysing patent %d/%d: %s", i, len(patents), title[:60]
        )
        try:
            analysis = _analyse_single(idea, patent)
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "[Similarity] Analysis failed for '%s': %s — using fallback.", title, exc
            )
            analysis = _fallback_analysis()

        entry = dict(patent)  # shallow copy — do not mutate original
        entry.update(analysis)
        scored.append(entry)

    # Sort by descending similarity_score then descending relevance_score
    scored.sort(
        key=lambda x: (x.get("similarity_score", 0.0), x.get("relevance_score", 0.0)),
        reverse=True,
    )

    logger.info(
        "[Similarity] Complete | scored=%d | top_score=%.3f",
        len(scored),
        scored[0].get("similarity_score", 0.0) if scored else 0.0,
    )
    return scored


# ── Private helpers ────────────────────────────────────────────────────────────


def _analyse_single(idea: str, patent: dict[str, Any]) -> dict[str, Any]:
    """Call the LLM to analyse one patent against the invention idea."""
    user_msg = _USER_TEMPLATE.format(
        idea=idea.strip(),
        title=patent.get("title", "N/A"),
        patent_id=patent.get("patent_id") or patent.get("publication_number") or "N/A",
        assignee=patent.get("assignee") or "N/A",
        filing_date=patent.get("filing_date") or "N/A",
        abstract=patent.get("abstract") or "Abstract not available.",
    )

    response = _client.chat.completions.create(
        model=AI_MODEL,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.05,        # near-deterministic for reproducibility
        max_tokens=500,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content
    data = json.loads(raw)

    # Validate and sanitise
    score = float(data.get("similarity_score", 0.0))
    data["similarity_score"] = max(0.0, min(1.0, score))

    overlaps = data.get("overlapping_concepts", [])
    data["overlapping_concepts"] = overlaps if isinstance(overlaps, list) else []

    diffs = data.get("differentiators", [])
    data["differentiators"] = diffs if isinstance(diffs, list) else []

    valid_proximities = {"HIGH", "MEDIUM", "LOW", "MINIMAL"}
    if data.get("claim_proximity") not in valid_proximities:
        data["claim_proximity"] = _proximity_from_score(data["similarity_score"])

    data["analysis_note"] = str(data.get("analysis_note", "")).strip()

    return data


def _proximity_from_score(score: float) -> str:
    if score >= 0.75:
        return "HIGH"
    if score >= 0.50:
        return "MEDIUM"
    if score >= 0.25:
        return "LOW"
    return "MINIMAL"


def _fallback_analysis() -> dict[str, Any]:
    """Conservative defaults used when LLM analysis fails."""
    return {
        "similarity_score": 0.0,
        "overlapping_concepts": [],
        "differentiators": ["Analysis could not be completed for this patent."],
        "claim_proximity": "MINIMAL",
        "analysis_note": "Automated analysis unavailable; manual review recommended.",
    }


def _stub_scores(patents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Return patents with placeholder analysis fields when no API key is configured.
    Preserves sort order (by relevance_score from retrieval layer).
    """
    return [
        {
            **p,
            "similarity_score": 0.0,
            "overlapping_concepts": [],
            "differentiators": ["AI analysis requires OPENAI_API_KEY to be configured."],
            "claim_proximity": "MINIMAL",
            "analysis_note": (
                "Similarity analysis is unavailable. Configure OPENAI_API_KEY "
                "to enable AI-powered prior art examination."
            ),
        }
        for p in patents
    ]
