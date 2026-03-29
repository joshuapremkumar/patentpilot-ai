"""
ui/results_view.py
------------------
Professional patent intelligence results dashboard.

Sections rendered:
  1. Executive Summary panel (full-width, analyst-voice text)
  2. KPI metrics row (risk score, novelty, patents, sources)
  3. Risk analysis panel (hero score + recommendation + concept tags)
  4. Prior art landscape overview
  5. Claim strategy panel
  6. Patent cards — 2-column grid, always-visible, colour-coded by similarity
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from analysis.risk_analyzer import RiskReport
from ui.components import (
    concept_tags_html,
    render_recommendation_banner,
    render_risk_badge,
    render_risk_gauge,
    _BORDER,
    _BRAND_BLUE,
    _TEXT_MUTED,
)

# ── Source metadata ────────────────────────────────────────────────────────────

_SOURCE_META = {
    "google_patents": {"label": "Google Patents", "colour": "#2563eb", "bg": "#eff6ff", "dot": "🔵"},
    "wipo":           {"label": "WIPO",           "colour": "#059669", "bg": "#ecfdf5", "dot": "🟢"},
    "uspto":          {"label": "USPTO",           "colour": "#d97706", "bg": "#fffbeb", "dot": "🟡"},
}

# ── Similarity tier colours ────────────────────────────────────────────────────

def _sim_tier(score: float) -> tuple[str, str, str, str]:
    """Return (label, text_colour, bg_colour, bar_colour) for a similarity score."""
    if score >= 0.75:
        return "Very High", "#b91c1c", "#fef2f2", "#ef4444"
    if score >= 0.50:
        return "High",      "#c2410c", "#fff7ed", "#f97316"
    if score >= 0.25:
        return "Moderate",  "#92400e", "#fffbeb", "#f59e0b"
    return "Low",           "#15803d", "#f0fdf4", "#22c55e"


# ── 1. Executive Summary ───────────────────────────────────────────────────────


def render_executive_summary(report: RiskReport) -> None:
    """Full-width analyst-voice executive summary panel."""
    st.markdown(
        f"""
        <div style="
            background:#f8fafc; border:1.5px solid {_BORDER};
            border-left:4px solid {_BRAND_BLUE};
            border-radius:10px; padding:1.2rem 1.4rem; margin-bottom:0.5rem;
        ">
            <div style="font-size:0.72rem; color:{_TEXT_MUTED}; font-weight:700;
                        text-transform:uppercase; letter-spacing:0.08em; margin-bottom:0.5rem;">
                ⚖️ Patent Counsel Opinion
            </div>
            <div style="font-size:0.95rem; color:#1e293b; line-height:1.7;">
                {report.executive_summary}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── 2. KPI metrics row ─────────────────────────────────────────────────────────


def render_summary_metrics(
    scored_patents: list[dict[str, Any]],
    report: RiskReport,
) -> None:
    """Top KPI bar — risk score, novelty, patents found, sources, peak similarity."""
    # Colour the risk score metric based on tier
    tier_colours = {"LOW": "#22c55e", "MEDIUM": "#f59e0b", "HIGH": "#f97316", "CRITICAL": "#ef4444"}
    tier_colour  = tier_colours.get(report.risk_tier, "#94a3b8")

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(
            f"""
            <div style="background:#f8fafc;border:1px solid {_BORDER};border-radius:10px;
                        padding:0.85rem 1rem;text-align:center;">
                <div style="font-size:0.7rem;color:#64748b;font-weight:700;text-transform:uppercase;
                            letter-spacing:0.05em;">Risk Score</div>
                <div style="font-size:2rem;font-weight:900;color:{tier_colour};line-height:1.1;">
                    {report.risk_score}<span style="font-size:0.9rem;color:{_TEXT_MUTED};">/100</span>
                </div>
                <div style="font-size:0.72rem;font-weight:700;color:{tier_colour};">{report.risk_tier}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.metric("Novelty Score",    f"{report.novelty_score}/100")
    with c3:
        st.metric("Patents Found",    len(scored_patents))
    with c4:
        n_sources = len({p.get("source") for p in scored_patents})
        st.metric("Databases Searched", n_sources)
    with c5:
        top_sim = max((p.get("similarity_score", 0.0) for p in scored_patents), default=0.0)
        st.metric("Peak Similarity",  f"{top_sim:.0%}")


# ── 3. Risk Analysis Panel ─────────────────────────────────────────────────────


def render_risk_report(report: RiskReport) -> None:
    """Full risk analysis section with hero score, recommendation, and detail panels."""
    st.markdown("### 📊 IP Risk Assessment")

    # ── Hero row: gauge left, recommendation right ──────────────────────────
    col_gauge, col_rec = st.columns([1, 2])

    with col_gauge:
        render_risk_gauge(report.risk_score, report.risk_tier)

    with col_rec:
        render_recommendation_banner(report.recommendation, report.confidence)
        st.markdown("<div style='margin-top:0.8rem;'></div>", unsafe_allow_html=True)

        # Similarity stats mini row
        sm1, sm2, sm3 = st.columns(3)
        with sm1:
            st.metric("Max Similarity",   f"{report.max_similarity:.0%}")
        with sm2:
            st.metric("Avg Similarity",   f"{report.avg_similarity:.0%}")
        with sm3:
            st.metric("Patents Analysed", report.patents_analysed)

    st.markdown("<div style='margin-top:1.2rem;'></div>", unsafe_allow_html=True)

    # ── Executive summary ──────────────────────────────────────────────────
    render_executive_summary(report)

    # ── Three detail expanders ─────────────────────────────────────────────
    col_a, col_b = st.columns(2)

    with col_a:
        if report.overlapping_concepts:
            with st.expander(
                f"🔴 Overlapping Concepts ({len(report.overlapping_concepts)})", expanded=True
            ):
                st.markdown(
                    concept_tags_html(report.overlapping_concepts, colour="red"),
                    unsafe_allow_html=True,
                )

        if report.blocking_patents:
            with st.expander(f"🚧 Blocking Prior Art ({len(report.blocking_patents)})"):
                for ref in report.blocking_patents:
                    st.markdown(
                        f"<div style='padding:4px 0;border-bottom:1px solid {_BORDER};"
                        f"font-size:0.85rem;color:#1e293b;'>⛔ {ref}</div>",
                        unsafe_allow_html=True,
                    )

    with col_b:
        if report.claim_strategy:
            with st.expander(
                f"💡 Claim Strategy ({len(report.claim_strategy)})", expanded=True
            ):
                for i, strategy in enumerate(report.claim_strategy, start=1):
                    st.markdown(
                        f"<div style='display:flex;gap:0.5rem;margin-bottom:0.5rem;"
                        f"font-size:0.85rem;color:#1e293b;'>"
                        f"<span style='background:#eff6ff;color:{_BRAND_BLUE};"
                        f"border-radius:4px;padding:1px 7px;font-weight:700;flex-shrink:0;'>{i}</span>"
                        f"<span>{strategy}</span></div>",
                        unsafe_allow_html=True,
                    )

        if report.prior_art_summary:
            with st.expander("🗺️ Prior Art Landscape"):
                st.markdown(
                    f"<div style='font-size:0.88rem;color:#334155;line-height:1.7;'>"
                    f"{report.prior_art_summary}</div>",
                    unsafe_allow_html=True,
                )


# ── 4. Patent Cards ────────────────────────────────────────────────────────────


def render_patent_table(scored_patents: list[dict[str, Any]]) -> None:
    """Filterable, sortable 2-column patent results gallery."""
    if not scored_patents:
        st.info("No patents retrieved. Try broadening your search query.")
        return

    st.markdown(f"### 📋 Prior Art Results — {len(scored_patents)} Patents")

    # ── Source distribution strip ───────────────────────────────────────────
    source_counts: dict[str, int] = {}
    for p in scored_patents:
        sk = p.get("source", "unknown")
        source_counts[sk] = source_counts.get(sk, 0) + 1

    badges = ""
    for sk, count in source_counts.items():
        meta = _SOURCE_META.get(sk, {"label": sk.upper(), "colour": "#6b7280", "bg": "#f3f4f6"})
        badges += (
            f"<span style='background:{meta['bg']};color:{meta['colour']};"
            f"border:1.5px solid {meta['colour']}33;border-radius:9999px;"
            f"padding:3px 12px;font-size:0.78rem;font-weight:700;margin-right:6px;'>"
            f"{meta['label']}&nbsp;·&nbsp;{count}</span>"
        )
    st.markdown(
        f"<div style='margin-bottom:1rem;'>{badges}</div>",
        unsafe_allow_html=True,
    )

    # ── Filter + sort bar ──────────────────────────────────────────────────
    all_sources = sorted({p.get("source", "unknown") for p in scored_patents})
    fcol1, fcol2 = st.columns([3, 1])
    with fcol1:
        selected_sources = st.multiselect(
            "Filter by database",
            options=all_sources,
            default=all_sources,
            format_func=lambda s: _SOURCE_META.get(s, {}).get("label", s.upper()),
        )
    with fcol2:
        sort_by = st.selectbox(
            "Sort by",
            options=["Similarity ↓", "Relevance ↓", "Filing Date ↓"],
            index=0,
        )

    filtered = [p for p in scored_patents if p.get("source") in selected_sources]

    if sort_by == "Relevance ↓":
        filtered.sort(key=lambda x: x.get("relevance_score", 0.0), reverse=True)
    elif sort_by == "Filing Date ↓":
        filtered.sort(key=lambda x: x.get("filing_date", ""), reverse=True)
    else:
        filtered.sort(key=lambda x: x.get("similarity_score", 0.0), reverse=True)

    if not filtered:
        st.warning("No results match the selected filters.")
        return

    # ── 2-column card grid ─────────────────────────────────────────────────
    col_a, col_b = st.columns(2)
    for idx, patent in enumerate(filtered, start=1):
        target_col = col_a if idx % 2 == 1 else col_b
        with target_col:
            _render_patent_card(idx, patent)


def _render_patent_card(idx: int, patent: dict[str, Any]) -> None:
    """
    Render a single patent as an always-visible card with:
      - Source badge + similarity chip (top strip)
      - Colour-coded similarity progress bar
      - Bold title
      - Shortened abstract (~220 chars)
      - Assignee / date metadata row
      - Clickable 'View Full Patent' link
      - Expandable AI analysis section
    """
    sim_score = float(patent.get("similarity_score", 0.0))
    sim_label, sim_text, sim_bg, bar_colour = _sim_tier(sim_score)

    source_key = patent.get("source", "")
    src_meta = _SOURCE_META.get(
        source_key,
        {"label": "Unknown", "colour": "#6b7280", "bg": "#f3f4f6", "dot": "⚪"},
    )

    title      = patent.get("title", "Untitled")
    patent_id  = patent.get("patent_id") or patent.get("publication_number") or "—"
    abstract   = patent.get("abstract", "")
    short_abs  = (abstract[:220] + "…") if len(abstract) > 220 else abstract
    assignee   = patent.get("assignee", "")
    pub_date   = patent.get("publication_date", "")
    link       = patent.get("link", "")
    sim_pct    = int(sim_score * 100)

    # Left border colour mirrors similarity tier
    left_border_colour = bar_colour

    st.markdown(
        f"""
        <div style="
            background:white;
            border:1.5px solid {_BORDER};
            border-left:4px solid {left_border_colour};
            border-radius:12px;
            padding:1rem 1.1rem 0.8rem 1.1rem;
            margin-bottom:0.9rem;
            box-shadow:0 1px 4px rgba(0,0,0,0.05);
        ">
            <!-- Top badge strip -->
            <div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:0.6rem;align-items:center;">
                <span style="background:{src_meta['bg']};color:{src_meta['colour']};
                             border-radius:5px;padding:2px 10px;
                             font-size:0.72rem;font-weight:700;letter-spacing:0.03em;">
                    {src_meta['label']}
                </span>
                <span style="background:{sim_bg};color:{sim_text};
                             border-radius:5px;padding:2px 10px;
                             font-size:0.72rem;font-weight:700;">
                    {sim_pct}% · {sim_label}
                </span>
                <span style="background:#f1f5f9;color:#475569;
                             border-radius:5px;padding:2px 10px;
                             font-size:0.72rem;font-weight:600;margin-left:auto;">
                    #{idx}
                </span>
            </div>

            <!-- Similarity bar -->
            <div style="margin-bottom:0.6rem;">
                <div style="display:flex;justify-content:space-between;
                            font-size:0.65rem;color:{_TEXT_MUTED};margin-bottom:2px;">
                    <span>CLAIM SIMILARITY</span>
                    <span style="color:{bar_colour};font-weight:700;">{sim_pct}%</span>
                </div>
                <div style="background:#f1f5f9;border-radius:9px;height:5px;overflow:hidden;">
                    <div style="background:{bar_colour};width:{sim_pct}%;height:100%;
                                border-radius:9px;"></div>
                </div>
            </div>

            <!-- Title -->
            <div style="font-size:0.92rem;font-weight:700;color:#0f172a;
                        line-height:1.35;margin-bottom:0.45rem;">
                {title}
            </div>

            <!-- Abstract -->
            <div style="font-size:0.81rem;color:#475569;line-height:1.55;
                        margin-bottom:0.55rem;">
                {short_abs if short_abs else "<em style='color:#94a3b8;'>No abstract available.</em>"}
            </div>

            <!-- Meta row -->
            <div style="display:flex;flex-wrap:wrap;gap:0.7rem;
                        font-size:0.75rem;color:#64748b;margin-bottom:0.55rem;">
                {"<span>🏢 " + assignee + "</span>" if assignee else ""}
                {"<span>📅 " + pub_date  + "</span>" if pub_date  else ""}
                <span style="color:#94a3b8;">📄 {patent_id}</span>
            </div>

            <!-- Link CTA -->
            {f'<a href="{link}" target="_blank" style="display:inline-block;background:#eff6ff;color:{_BRAND_BLUE};border:1.5px solid #bfdbfe;border-radius:7px;padding:4px 14px;font-size:0.78rem;font-weight:700;text-decoration:none;">🔗 View Full Patent →</a>' if link else ""}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Expandable AI analysis (separate from the card HTML) ──────────────
    has_analysis = (
        patent.get("overlapping_concepts")
        or patent.get("differentiators")
        or patent.get("analysis_note")
    )
    if has_analysis:
        with st.expander(f"🔬 AI Analysis — {title[:55]}…" if len(title) > 55 else f"🔬 AI Analysis — {title}"):
            acol1, acol2 = st.columns(2)

            with acol1:
                overlaps = patent.get("overlapping_concepts", [])
                if overlaps:
                    st.markdown(
                        f"<div style='font-size:0.72rem;font-weight:700;color:#b91c1c;"
                        f"text-transform:uppercase;letter-spacing:0.05em;margin-bottom:3px;'>"
                        f"🔴 Overlapping Concepts</div>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(concept_tags_html(overlaps, colour="red"), unsafe_allow_html=True)

            with acol2:
                diffs = patent.get("differentiators", [])
                if diffs:
                    st.markdown(
                        f"<div style='font-size:0.72rem;font-weight:700;color:#15803d;"
                        f"text-transform:uppercase;letter-spacing:0.05em;margin-bottom:3px;'>"
                        f"✳️ Differentiators</div>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(concept_tags_html(diffs, colour="green"), unsafe_allow_html=True)

            if patent.get("analysis_note"):
                st.markdown(
                    f"<div style='margin-top:0.5rem;font-size:0.82rem;color:#475569;"
                    f"font-style:italic;border-top:1px solid {_BORDER};padding-top:0.4rem;'>"
                    f"🔎 {patent['analysis_note']}</div>",
                    unsafe_allow_html=True,
                )
