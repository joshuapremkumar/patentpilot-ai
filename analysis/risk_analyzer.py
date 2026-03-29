"""
analysis/risk_analyzer.py
--------------------------
Advanced patent intelligence engine.

Synthesises similarity analysis across retrieved prior art into a structured
IP risk assessment.  Output is designed for consumption by both the UI layer
and downstream decision workflows.

RiskReport fields:
  risk_score          int 0–100     (0 = no risk, 100 = certain conflict)
  risk_tier           str           LOW | MEDIUM | HIGH | CRITICAL
  recommendation      str           FILE | MODIFY | AVOID
  confidence          str           HIGH | MEDIUM | LOW
  executive_summary   str           3–5 sentence professional assessment
  overlapping_concepts list[str]    consolidated concept overlaps across all patents
  blocking_patents    list[str]     patent IDs / titles most likely to block filing
  claim_strategy      list[str]     specific claim angles that remain defensible
  prior_art_summary   str           landscape overview of retrieved prior art
  max_similarity      float
  avg_similarity      float
  patents_analysed    int
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import openai

from config.settings import AI_MODEL, OPENAI_API_KEY
from utils.logger import get_logger

logger = get_logger(__name__)

_client: openai.OpenAI | None = openai.OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# ── Risk tier thresholds (risk_score 0-100) ────────────────────────────────────

_TIER_THRESHOLDS: list[tuple[int, str]] = [
    (80, "CRITICAL"),
    (60, "HIGH"),
    (35, "MEDIUM"),
    (0,  "LOW"),
]

# ── Recommendation mapping ─────────────────────────────────────────────────────

_RECOMMENDATION_MAP: dict[str, str] = {
    "FILE":   "FILE",
    "MODIFY": "MODIFY",
    "AVOID":  "AVOID",
}

# ── Prompts ────────────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """\
You are a Board-certified Patent Attorney and IP strategist with 25 years of
experience advising Fortune 500 companies and deep-tech startups.

Your mandate is to deliver a rigorous, defensible IP risk assessment for a
disclosed invention against a corpus of prior art retrieved from Google Patents,
WIPO PatentScope, and the USPTO database.

Standards applied:
• 35 U.S.C. §§ 102/103 for novelty and non-obviousness
• PCT Rule 33 for international prior art evaluation
• EPO problem-solution approach for inventive step

Tone: authoritative, precise, professional.  No hedging language.
Return ONLY valid JSON.\
"""

_USER_TEMPLATE = """\
INVENTION DISCLOSURE
====================
{idea}

PRIOR ART CORPUS ({patent_count} patents retrieved across {source_count} databases)
====================================================================================
{patents_json}

STATISTICAL SUMMARY
===================
Maximum similarity score : {max_sim:.2%}
Average similarity score : {avg_sim:.2%}
Patents with HIGH claim proximity: {high_proximity_count}

ASSESSMENT REQUEST
==================
Produce a JSON object with these exact keys:

{{
  "risk_score": <integer 0-100 — composite IP risk score.
                0 = no prior art conflict, clear path to grant.
                100 = existing patents fully anticipate the invention;
                filing is inadvisable>,

  "risk_tier": "<LOW | MEDIUM | HIGH | CRITICAL>",

  "recommendation": "<FILE | MODIFY | AVOID>",

  "confidence": "<HIGH | MEDIUM | LOW — confidence in this assessment given
                  the quality and completeness of retrieved prior art>",

  "executive_summary": "<3-5 sentences written in the voice of a senior patent
                         attorney delivering a formal IP opinion.  Reference
                         specific patents by ID or title where applicable.
                         State the primary basis for the recommendation.>",

  "overlapping_concepts": [
    "<specific technical concept, method, or element that appears in BOTH the
     invention AND one or more prior art patents>",
    ...  (list all material overlaps found across the corpus)
  ],

  "blocking_patents": [
    "<patent ID or title of the most problematic prior art — those most likely
     to be cited against the application>",
    ...
  ],

  "claim_strategy": [
    "<specific, actionable claim angle that differentiates the invention from
     the prior art corpus and could support an independent claim>",
    ...  (minimum 2 strategies if recommendation is FILE or MODIFY)
  ],

  "prior_art_summary": "<2-3 sentence overview of the prior art landscape
                         as revealed by the retrieved patents.  Characterise
                         the state of the art and the density of prior art
                         in this technical field.>"
}}
"""


# ── Data Model ─────────────────────────────────────────────────────────────────


@dataclass
class RiskReport:
    risk_score: int
    risk_tier: str
    recommendation: str
    confidence: str
    executive_summary: str
    overlapping_concepts: list[str]
    blocking_patents: list[str]
    claim_strategy: list[str]
    prior_art_summary: str
    max_similarity: float
    avg_similarity: float
    patents_analysed: int
    # Legacy aliases kept for backward compatibility with existing UI code
    key_risks: list[str] = field(default_factory=list)
    suggested_claim_angles: list[str] = field(default_factory=list)
    prior_art_concerns: str = ""
    novelty_score: int = 0                    # inverse of risk_score
    filing_recommendation: str = ""           # legacy alias
    recommendation_rationale: str = ""        # legacy alias

    def __post_init__(self) -> None:
        # Populate legacy fields from new canonical fields
        self.novelty_score = max(0, 100 - self.risk_score)
        self.filing_recommendation = self.recommendation
        self.recommendation_rationale = self.executive_summary
        self.key_risks = self.overlapping_concepts
        self.suggested_claim_angles = self.claim_strategy
        self.prior_art_concerns = self.prior_art_summary
        # Ensure risk_tier is valid
        if self.risk_tier not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            self.risk_tier = _score_to_tier(self.risk_score)
        # Ensure recommendation is valid
        if self.recommendation not in ("FILE", "MODIFY", "AVOID"):
            self.recommendation = _infer_recommendation(self.risk_score)
        self.filing_recommendation = self.recommendation
        # risk_level alias used by some UI components
        self.risk_level = self.risk_tier

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_score":           self.risk_score,
            "risk_tier":            self.risk_tier,
            "risk_level":           self.risk_tier,
            "recommendation":       self.recommendation,
            "confidence":           self.confidence,
            "executive_summary":    self.executive_summary,
            "overlapping_concepts": self.overlapping_concepts,
            "blocking_patents":     self.blocking_patents,
            "claim_strategy":       self.claim_strategy,
            "prior_art_summary":    self.prior_art_summary,
            "max_similarity":       round(self.max_similarity, 3),
            "avg_similarity":       round(self.avg_similarity, 3),
            "patents_analysed":     self.patents_analysed,
            "novelty_score":        self.novelty_score,
        }


# ── Public API ─────────────────────────────────────────────────────────────────


def analyse_risk(
    idea: str,
    scored_patents: list[dict[str, Any]],
) -> RiskReport:
    """
    Generate a comprehensive IP risk report for the invention.

    Args:
        idea:           Full invention disclosure text.
        scored_patents: Output of similarity.score_similarity() — normalised
                        patent dicts enriched with similarity analysis fields.

    Returns:
        RiskReport dataclass with all assessment fields populated.
    """
    if not scored_patents:
        logger.warning("[RiskAnalyzer] No patents provided — returning null report.")
        return _null_report()

    similarities = [float(p.get("similarity_score", 0.0)) for p in scored_patents]
    max_sim = max(similarities, default=0.0)
    avg_sim = sum(similarities) / len(similarities) if similarities else 0.0

    logger.info(
        "[RiskAnalyzer] Starting risk analysis | patents=%d | max_sim=%.3f | avg_sim=%.3f",
        len(scored_patents), max_sim, avg_sim,
    )

    if not _client:
        logger.warning(
            "[RiskAnalyzer] OPENAI_API_KEY not set — using rule-based fallback."
        )
        return _rule_based_report(idea, scored_patents, max_sim, avg_sim)

    try:
        report = _ai_report(idea, scored_patents, max_sim, avg_sim)
        logger.info(
            "[RiskAnalyzer] AI report complete | risk_score=%d | tier=%s | recommendation=%s",
            report.risk_score, report.risk_tier, report.recommendation,
        )
        return report
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "[RiskAnalyzer] AI analysis failed: %s — falling back to rule-based.", exc
        )
        return _rule_based_report(idea, scored_patents, max_sim, avg_sim)


# ── AI-powered analysis ────────────────────────────────────────────────────────


def _ai_report(
    idea: str,
    scored_patents: list[dict],
    max_sim: float,
    avg_sim: float,
) -> RiskReport:
    """Invoke the LLM to produce the full patent intelligence report."""
    # Send the top-7 most similar patents to maximise signal without overflow
    top = sorted(
        scored_patents,
        key=lambda x: (x.get("similarity_score", 0.0), x.get("relevance_score", 0.0)),
        reverse=True,
    )[:7]

    high_proximity_count = sum(
        1 for p in top if p.get("claim_proximity") == "HIGH"
    )

    patent_summaries = [
        {
            "patent_id":            p.get("patent_id") or p.get("publication_number") or "N/A",
            "title":                p.get("title", "N/A"),
            "source":               p.get("source_label") or p.get("source", "N/A"),
            "similarity_score":     round(float(p.get("similarity_score", 0.0)), 3),
            "claim_proximity":      p.get("claim_proximity", "N/A"),
            "overlapping_concepts": p.get("overlapping_concepts", []),
            "differentiators":      p.get("differentiators", []),
            "analysis_note":        p.get("analysis_note", ""),
            "assignee":             p.get("assignee", "N/A"),
            "filing_date":          p.get("filing_date", "N/A"),
        }
        for p in top
    ]

    sources_used = sorted({p.get("source_label") or p.get("source", "") for p in scored_patents})

    user_msg = _USER_TEMPLATE.format(
        idea=idea.strip(),
        patent_count=len(scored_patents),
        source_count=len(sources_used),
        patents_json=json.dumps(patent_summaries, indent=2),
        max_sim=max_sim,
        avg_sim=avg_sim,
        high_proximity_count=high_proximity_count,
    )

    response = _client.chat.completions.create(
        model=AI_MODEL,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        temperature=0.15,
        max_tokens=900,
        response_format={"type": "json_object"},
    )

    data = json.loads(response.choices[0].message.content)

    risk_score = int(max(0, min(100, data.get("risk_score", 50))))
    risk_tier = data.get("risk_tier") or _score_to_tier(risk_score)
    recommendation = _RECOMMENDATION_MAP.get(
        str(data.get("recommendation", "")).upper(),
        _infer_recommendation(risk_score),
    )

    return RiskReport(
        risk_score=risk_score,
        risk_tier=risk_tier,
        recommendation=recommendation,
        confidence=data.get("confidence", "MEDIUM"),
        executive_summary=data.get("executive_summary", "").strip(),
        overlapping_concepts=_as_list(data.get("overlapping_concepts")),
        blocking_patents=_as_list(data.get("blocking_patents")),
        claim_strategy=_as_list(data.get("claim_strategy")),
        prior_art_summary=data.get("prior_art_summary", "").strip(),
        max_similarity=max_sim,
        avg_similarity=avg_sim,
        patents_analysed=len(scored_patents),
    )


# ── Rule-based fallback ────────────────────────────────────────────────────────


def _rule_based_report(
    idea: str,  # noqa: ARG001
    scored_patents: list[dict],
    max_sim: float,
    avg_sim: float,
) -> RiskReport:
    """
    Deterministic rule-based report used when AI is unavailable.
    Based solely on similarity score thresholds.
    """
    # Map similarity to risk score: risk_score = similarity × 100 with a
    # composite of max and average to reduce volatility.
    composite_sim = (max_sim * 0.7) + (avg_sim * 0.3)
    risk_score = int(round(composite_sim * 100))
    risk_tier = _score_to_tier(risk_score)
    recommendation = _infer_recommendation(risk_score)

    # Pull the top-3 most similar titles as blocking candidates
    top3 = sorted(scored_patents, key=lambda x: x.get("similarity_score", 0.0), reverse=True)[:3]
    blocking = [
        f"{p.get('patent_id') or 'Unknown ID'} — {p.get('title', 'Untitled')}"
        for p in top3
        if p.get("similarity_score", 0.0) > 0.3
    ]

    # Consolidate overlapping concepts across all patents
    all_overlaps: list[str] = []
    for p in scored_patents:
        all_overlaps.extend(p.get("overlapping_concepts", []))
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique_overlaps: list[str] = []
    for c in all_overlaps:
        cl = c.lower()
        if cl not in seen:
            seen.add(cl)
            unique_overlaps.append(c)

    if risk_score >= 80:
        summary = (
            f"The prior art search has identified {len(scored_patents)} patents with a "
            f"maximum similarity coefficient of {max_sim:.0%}. The identified prior art "
            "substantially anticipates the core claims of the disclosed invention. "
            "Based on a preliminary examination under 35 U.S.C. § 102, filing in the "
            "current form is not recommended without comprehensive claim amendment. "
            "Immediate engagement of patent counsel is strongly advised."
        )
    elif risk_score >= 60:
        summary = (
            f"The prior art landscape reveals {len(scored_patents)} potentially relevant "
            f"references, with a peak similarity of {max_sim:.0%}. While the invention "
            "retains distinguishable characteristics, significant claim modification will "
            "be required to establish a defensible scope of protection. An examiner is "
            "likely to cite the identified blocking patents under § 103 obviousness. "
            "Prosecution strategy should focus on structural and functional differentiation."
        )
    elif risk_score >= 35:
        summary = (
            f"A review of {len(scored_patents)} retrieved patents indicates moderate prior "
            f"art density, with average similarity of {avg_sim:.0%}. The invention "
            "demonstrates sufficient differentiation to support a patent application, "
            "provided claims are carefully scoped to avoid the identified prior art. "
            "A formal freedom-to-operate analysis is recommended prior to commercialisation."
        )
    else:
        summary = (
            f"The prior art search returned {len(scored_patents)} patents with low "
            f"similarity (maximum {max_sim:.0%}). The disclosed invention appears "
            "to occupy a relatively unencumbered technical space. A well-drafted patent "
            "application targeting the novel elements is expected to achieve grant. "
            "Proceed with preparation of a formal patent application."
        )

    return RiskReport(
        risk_score=risk_score,
        risk_tier=risk_tier,
        recommendation=recommendation,
        confidence="MEDIUM",
        executive_summary=summary,
        overlapping_concepts=unique_overlaps[:10],
        blocking_patents=blocking,
        claim_strategy=_default_claim_strategy(recommendation),
        prior_art_summary=(
            f"The retrieved corpus spans {len({p.get('source') for p in scored_patents})} "
            f"database(s) and {len(scored_patents)} distinct patent references. "
            f"The highest-similarity reference scores {max_sim:.0%}, indicating "
            f"{'substantial' if max_sim > 0.6 else 'moderate' if max_sim > 0.3 else 'limited'} "
            "prior art density in this technical domain."
        ),
        max_similarity=max_sim,
        avg_similarity=avg_sim,
        patents_analysed=len(scored_patents),
    )


def _null_report() -> RiskReport:
    """Return a placeholder report when no patents were retrieved."""
    return RiskReport(
        risk_score=0,
        risk_tier="LOW",
        recommendation="FILE",
        confidence="LOW",
        executive_summary=(
            "No prior art was retrieved from the searched databases. This may indicate "
            "a highly novel invention, insufficient search coverage, or a connectivity "
            "issue with the patent databases. A manual prior art search is strongly "
            "recommended before drawing conclusions regarding patentability."
        ),
        overlapping_concepts=[],
        blocking_patents=[],
        claim_strategy=["Conduct a manual prior art search before drafting claims."],
        prior_art_summary="No prior art retrieved. Search coverage may be incomplete.",
        max_similarity=0.0,
        avg_similarity=0.0,
        patents_analysed=0,
    )


# ── Utilities ──────────────────────────────────────────────────────────────────


def _score_to_tier(score: int) -> str:
    for threshold, tier in _TIER_THRESHOLDS:
        if score >= threshold:
            return tier
    return "LOW"


def _infer_recommendation(risk_score: int) -> str:
    if risk_score >= 70:
        return "AVOID"
    if risk_score >= 35:
        return "MODIFY"
    return "FILE"


def _as_list(value: Any) -> list[str]:
    """Safely coerce a value to list[str]."""
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _default_claim_strategy(recommendation: str) -> list[str]:
    if recommendation == "FILE":
        return [
            "Draft broad independent claims covering the core novel mechanism.",
            "Include dependent claims with specific implementation details as fallback positions.",
        ]
    if recommendation == "MODIFY":
        return [
            "Narrow independent claims to focus on the specific differentiated elements.",
            "Add structural or functional limitations absent from identified prior art.",
            "Consider continuation or CIP strategy to capture incremental improvements.",
        ]
    return [
        "Commission a freedom-to-operate study before any commercialisation activity.",
        "Evaluate design-around options to achieve business objectives without infringement.",
    ]
