"""
app.py
------
PatentPilot AI — Streamlit application entry point.

Pipeline (4 stages):
  Stage 1 — Patent Retrieval    : TinyFish browser agent searches each source
  Stage 2 — Data Extraction     : Normalise + deduplicate via research orchestrator
  Stage 3 — Similarity Analysis : GPT-4o scores claim proximity per patent
  Stage 4 — Risk Report         : Synthesise IP risk score + filing recommendation

Local:
    streamlit run app.py

Streamlit Cloud:
    Add TINYFISH_API_KEY and OPENAI_API_KEY via the Secrets manager.
"""

from __future__ import annotations

import sys
import os
import math

# Project root must be first on sys.path so all internal imports resolve
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import streamlit as st

st.set_page_config(
    page_title="PatentPilot AI",
    page_icon="⚓",
    layout="wide",
    initial_sidebar_state="collapsed",
    menu_items={
        "Get Help": None,
        "Report a bug": None,
        "About": "PatentPilot AI — Autonomous patent intelligence powered by TinyFish.",
    },
)

# ── Lazy imports (after sys.path is configured) ────────────────────────────────

from agents.web_agent import PatentWebAgent, PatentResult
from analysis.similarity import score_similarity
from analysis.risk_analyzer import analyse_risk
from utils.logger import get_logger
from ui.components import (
    render_header,
    render_footer,
    render_search_form,
    render_landing,
    render_pipeline_tracker,
    render_step_status,
    render_error,
    render_warning,
)
from ui.results_view import (
    render_summary_metrics,
    render_risk_report,
    render_patent_table,
)

logger = get_logger("app")

# ── Source registry ────────────────────────────────────────────────────────────

_SOURCE_MAP = {
    "Google Patents": ("google_patents", "search_google_patents"),
    "WIPO":           ("wipo",           "search_wipo"),
    "USPTO":          ("uspto",          "search_uspto"),
}


# ── Application ────────────────────────────────────────────────────────────────


def main() -> None:
    render_header()

    idea, selected_sources, submitted = render_search_form()

    if not submitted:
        render_landing()
        render_footer()
        return

    # ── Input validation ───────────────────────────────────────────────────────
    if not idea:
        render_error("Please describe your invention idea before running the analysis.")
        render_footer()
        return

    if len(idea.split()) < 5:
        render_error(
            "Your invention description is too short. "
            "Please provide at least a few sentences describing the technical concept."
        )
        render_footer()
        return

    if not selected_sources:
        render_error("Select at least one patent database to search.")
        render_footer()
        return

    # ── Pipeline execution ─────────────────────────────────────────────────────
    st.markdown("---")
    _run_pipeline(idea, selected_sources)
    render_footer()


def _run_pipeline(idea: str, selected_sources: list[str]) -> None:
    """
    Execute the four-stage patent intelligence pipeline with live UI updates.

    Stage progress is shown via a persistent pipeline tracker + per-source
    status messages.  Each stage's UI placeholder is cleared before the next
    stage renders its results.
    """
    logger.info("=" * 70)
    logger.info("[Pipeline] Starting | sources=%s", selected_sources)
    logger.info("[Pipeline] Idea: %s…", idea[:80])
    logger.info("=" * 70)

    # Persistent pipeline tracker (always visible)
    tracker_slot = st.empty()
    status_slot  = st.empty()

    # ── STAGE 1: Patent Retrieval ──────────────────────────────────────────────

    with tracker_slot.container():
        render_pipeline_tracker(current_step=1)

    agent = PatentWebAgent()
    all_by_source: dict[str, list[PatentResult]] = {}
    source_statuses: dict[int, str] = {}

    for source_label in selected_sources:
        source_key, method_name = _SOURCE_MAP[source_label]

        with status_slot.container():
            render_step_status(
                f"Browsing {source_label} — multi-step browser automation in progress…",
                source=source_label,
            )

        logger.info("[Pipeline] Searching %s…", source_label)

        try:
            method = getattr(agent, method_name)
            results: list[PatentResult] = method(idea)
            all_by_source[source_key] = results
            logger.info("[Pipeline] %s → %d results", source_label, len(results))
        except TimeoutError as exc:
            logger.error("[Pipeline] %s timed out: %s", source_label, exc)
            all_by_source[source_key] = []
            with status_slot.container():
                render_warning(f"{source_label} browser task timed out — continuing with remaining sources.")
        except RuntimeError as exc:
            logger.error("[Pipeline] %s failed: %s", source_label, exc)
            all_by_source[source_key] = []
            with status_slot.container():
                render_warning(f"{source_label} browser task failed: {str(exc)[:200]}")
        except Exception as exc:  # noqa: BLE001
            logger.error("[Pipeline] %s unexpected error: %s", source_label, exc, exc_info=True)
            all_by_source[source_key] = []
            with status_slot.container():
                render_warning(f"Unexpected error from {source_label} — source skipped.")

    source_statuses[1] = "done"

    # ── STAGE 2: Normalise + Deduplicate ───────────────────────────────────────

    with tracker_slot.container():
        render_pipeline_tracker(current_step=2, statuses=source_statuses)
    with status_slot.container():
        render_step_status("Normalising and deduplicating patent records across sources…")

    logger.info("[Pipeline] Normalising results…")

    # Source label map and base weights (mirrors orchestrator SOURCE_REGISTRY)
    _LABEL_MAP = {
        "google_patents": "Google Patents",
        "wipo":           "WIPO",
        "uspto":          "USPTO",
    }
    _WEIGHT_MAP = {
        "google_patents": 1.00,
        "wipo":           0.95,
        "uspto":          0.90,
    }

    # Flatten all raw PatentResult → dicts, injecting relevance metadata
    all_flat: list[dict] = []
    for key, patents in all_by_source.items():
        base_weight = _WEIGHT_MAP.get(key, 1.0)
        for rank, patent in enumerate(patents, start=1):
            d = patent.to_dict()
            # Heuristic relevance: position-decay identical to orchestrator
            d["relevance_score"] = round(base_weight * (1.0 / math.sqrt(rank)), 4)
            d["source_label"] = _LABEL_MAP.get(d.get("source", ""), d.get("source", "").upper())
            all_flat.append(d)

    # Deduplicate by patent_id (keep highest relevance_score copy)
    unique_patents = _deduplicate_dicts(all_flat)

    logger.info(
        "[Pipeline] Normalised | raw=%d | unique=%d", len(all_flat), len(unique_patents)
    )

    if not unique_patents:
        status_slot.empty()
        tracker_slot.empty()
        render_error(
            "No patents were retrieved from the selected databases. "
            "Try a different invention description or broaden your search terms."
        )
        return

    source_statuses[2] = "done"

    # ── STAGE 3: Similarity Analysis ──────────────────────────────────────────

    with tracker_slot.container():
        render_pipeline_tracker(current_step=3, statuses=source_statuses)
    with status_slot.container():
        render_step_status(
            f"Running AI similarity analysis across {len(unique_patents)} patents…"
        )

    logger.info("[Pipeline] Scoring similarity for %d patents…", len(unique_patents))
    scored_patents = score_similarity(idea, unique_patents)
    source_statuses[3] = "done"

    logger.info("[Pipeline] Similarity scoring complete.")

    # ── STAGE 4: Risk Report ───────────────────────────────────────────────────

    with tracker_slot.container():
        render_pipeline_tracker(current_step=4, statuses=source_statuses)
    with status_slot.container():
        render_step_status("Synthesising IP risk assessment and filing recommendation…")

    logger.info("[Pipeline] Generating risk report…")
    risk_report = analyse_risk(idea, scored_patents)
    source_statuses[4] = "done"

    logger.info(
        "[Pipeline] Complete | risk_score=%d | recommendation=%s | confidence=%s",
        risk_report.risk_score, risk_report.recommendation, risk_report.confidence,
    )

    # ── Clear pipeline tracker, render results ────────────────────────────────

    tracker_slot.empty()
    status_slot.empty()

    render_success_banner(risk_report.recommendation, len(scored_patents))
    st.markdown("---")
    render_summary_metrics(scored_patents, risk_report)
    st.markdown("---")
    render_risk_report(risk_report)
    st.markdown("---")
    render_patent_table(scored_patents)


# ── Helpers ────────────────────────────────────────────────────────────────────


def render_success_banner(recommendation: str, count: int) -> None:
    """Full-width completion hero strip with recommendation colour coding."""
    rec_styles = {
        "FILE":   ("✅", "#15803d", "#f0fdf4", "#16a34a"),
        "MODIFY": ("🔧", "#b45309", "#fffbeb", "#d97706"),
        "AVOID":  ("🚫", "#b91c1c", "#fef2f2", "#dc2626"),
    }
    icon, text_col, bg_col, border_col = rec_styles.get(recommendation, rec_styles["FILE"])

    label_map = {"FILE": "FILE PATENT", "MODIFY": "MODIFY & FILE", "AVOID": "DO NOT FILE"}
    rec_label = label_map.get(recommendation, recommendation)

    st.markdown(
        f"""
        <div style="
            background:{bg_col};
            border:2px solid {border_col};
            border-radius:14px;
            padding:1rem 1.6rem;
            display:flex;align-items:center;justify-content:space-between;
            flex-wrap:wrap;gap:0.8rem;
            margin-bottom:0.5rem;
        ">
            <div style="display:flex;align-items:center;gap:0.8rem;">
                <span style="font-size:1.8rem;">{icon}</span>
                <div>
                    <div style="font-size:0.68rem;color:#64748b;font-weight:700;
                                text-transform:uppercase;letter-spacing:0.08em;">
                        Analysis Complete
                    </div>
                    <div style="font-size:1.1rem;font-weight:800;color:{text_col};">
                        Recommendation: {rec_label}
                    </div>
                </div>
            </div>
            <div style="font-size:0.82rem;color:#64748b;font-weight:500;">
                {count} patent(s) examined · Scroll down for full IP risk report
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _deduplicate_dicts(patents: list[dict]) -> list[dict]:
    """
    Deduplicate patent dicts by patent_id.
    When collision occurs, keep the entry with the higher relevance_score.
    """
    seen: dict[str, dict] = {}
    no_id: list[dict] = []

    for p in patents:
        pid = (p.get("patent_id") or p.get("publication_number") or "").strip().lower()
        if not pid:
            no_id.append(p)
            continue
        if pid not in seen:
            seen[pid] = p
        else:
            if float(p.get("relevance_score", 0)) > float(seen[pid].get("relevance_score", 0)):
                seen[pid] = p

    unique = list(seen.values()) + no_id
    unique.sort(key=lambda x: float(x.get("relevance_score", 0)), reverse=True)
    return unique


if __name__ == "__main__":
    main()
