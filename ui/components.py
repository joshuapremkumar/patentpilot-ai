"""
ui/components.py
----------------
Reusable Streamlit UI components — PatentPilot AI SaaS dashboard.

Design language: dark-accented sidebar-free layout with a monochrome primary
palette, data-dense metric cards, inline status pipeline, and colour-coded
risk visualisation.  All HTML/CSS is inlined to avoid external dependencies.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

# ── Colour palette ─────────────────────────────────────────────────────────────

_BRAND_BLUE   = "#1a56db"
_BRAND_DARK   = "#0f172a"
_TEXT_MUTED   = "#94a3b8"
_SURFACE      = "#f8fafc"
_BORDER       = "#e2e8f0"

_RISK_PALETTE = {
    "LOW":      {"bg": "#f0fdf4", "border": "#16a34a", "text": "#15803d", "dot": "#22c55e"},
    "MEDIUM":   {"bg": "#fffbeb", "border": "#d97706", "text": "#b45309", "dot": "#f59e0b"},
    "HIGH":     {"bg": "#fff7ed", "border": "#ea580c", "text": "#c2410c", "dot": "#f97316"},
    "CRITICAL": {"bg": "#fef2f2", "border": "#dc2626", "text": "#b91c1c", "dot": "#ef4444"},
}

_RECOMMENDATION_PALETTE = {
    "FILE":   {"bg": "#f0fdf4", "border": "#16a34a", "text": "#15803d", "icon": "✅", "label": "FILE PATENT"},
    "MODIFY": {"bg": "#fffbeb", "border": "#d97706", "text": "#b45309", "icon": "🔧", "label": "MODIFY & FILE"},
    "AVOID":  {"bg": "#fef2f2", "border": "#dc2626", "text": "#b91c1c", "icon": "🚫", "label": "DO NOT FILE"},
    # Legacy aliases
    "PROCEED":                    {"bg": "#f0fdf4", "border": "#16a34a", "text": "#15803d", "icon": "✅", "label": "FILE PATENT"},
    "PROCEED_WITH_MODIFICATIONS": {"bg": "#fffbeb", "border": "#d97706", "text": "#b45309", "icon": "🔧", "label": "MODIFY & FILE"},
    "CONDUCT_FURTHER_SEARCH":     {"bg": "#eff6ff", "border": "#2563eb", "text": "#1d4ed8", "icon": "🔍", "label": "FURTHER RESEARCH"},
    "DO_NOT_FILE":                {"bg": "#fef2f2", "border": "#dc2626", "text": "#b91c1c", "icon": "🚫", "label": "DO NOT FILE"},
}


# ── Global styles ──────────────────────────────────────────────────────────────


def inject_global_css() -> None:
    """Inject global CSS once at app startup."""
    st.markdown(
        """
        <style>
        /* Reduce default Streamlit top padding */
        .block-container { padding-top: 1.5rem !important; }

        /* Metric card polish */
        [data-testid="stMetric"] {
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            padding: 0.85rem 1rem;
        }
        [data-testid="stMetricLabel"] { font-size: 0.75rem; color: #64748b; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; }
        [data-testid="stMetricValue"] { font-size: 1.7rem; font-weight: 800; color: #0f172a; }

        /* Expander polish */
        .streamlit-expanderHeader { font-weight: 600; color: #1e293b; }

        /* Progress bar colour */
        [data-testid="stProgressBar"] > div { background: #1a56db !important; }

        /* Tag chip style (used for concept tags) */
        .concept-tag {
            display: inline-block;
            background: #eff6ff;
            color: #1d4ed8;
            border: 1px solid #bfdbfe;
            border-radius: 9999px;
            padding: 2px 10px;
            font-size: 0.78rem;
            font-weight: 500;
            margin: 2px 3px 2px 0;
            white-space: nowrap;
        }
        .concept-tag.red   { background:#fef2f2; color:#b91c1c; border-color:#fecaca; }
        .concept-tag.green { background:#f0fdf4; color:#15803d; border-color:#bbf7d0; }
        .concept-tag.amber { background:#fffbeb; color:#b45309; border-color:#fde68a; }

        /* Section headings */
        .pp-section-title {
            font-size: 1.05rem;
            font-weight: 700;
            color: #0f172a;
            letter-spacing: -0.01em;
            margin-bottom: 0.4rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ── Header / Footer ────────────────────────────────────────────────────────────


def render_header() -> None:
    inject_global_css()
    st.markdown(
        f"""
        <div style="
            display:flex; align-items:center; gap:0.8rem;
            padding:0.6rem 0 1rem 0; border-bottom:2px solid {_BORDER};
            margin-bottom:1.5rem;
        ">
            <div style="
                background:{_BRAND_BLUE}; color:white;
                width:44px; height:44px; border-radius:12px;
                display:flex; align-items:center; justify-content:center;
                font-size:1.4rem; flex-shrink:0;
            ">⚓</div>
            <div>
                <div style="font-size:1.55rem; font-weight:800; color:{_BRAND_DARK}; line-height:1.1;">
                    PatentPilot AI
                </div>
                <div style="font-size:0.8rem; color:{_TEXT_MUTED}; margin-top:1px;">
                    Autonomous patent intelligence · TinyFish Web Agent · USPTO · WIPO · Google Patents
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_footer() -> None:
    st.markdown(
        f"""
        <div style="
            border-top:1px solid {_BORDER}; margin-top:3rem; padding-top:1rem;
            display:flex; justify-content:space-between; align-items:center;
            color:{_TEXT_MUTED}; font-size:0.75rem;
        ">
            <span>© 2026 PatentPilot AI — For research purposes only. Not legal advice.</span>
            <span>Powered by TinyFish Web Agent + GPT-4o</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Search Form ────────────────────────────────────────────────────────────────


def render_search_form() -> tuple[str, list[str], bool]:
    """
    Render the invention input form.

    Returns:
        (idea: str, selected_sources: list[str], submitted: bool)
    """
    with st.form("patent_search_form", clear_on_submit=False):
        idea = st.text_area(
            "Invention Disclosure",
            height=140,
            placeholder=(
                "Describe your invention in detail — include the technical mechanism, "
                "novel elements, and intended application domain.\n\n"
                "Example: A self-calibrating micro-inverter array for bifacial solar modules "
                "using distributed MPPT with real-time irradiance mapping via a mesh of "
                "low-power optical sensors, enabling per-cell optimisation without a "
                "central controller…"
            ),
            help="The more detail you provide, the more precise the prior art analysis.",
        )

        col_sources, col_btn = st.columns([3, 1])
        with col_sources:
            sources = st.multiselect(
                "Databases",
                options=["Google Patents", "WIPO", "USPTO"],
                default=["Google Patents", "WIPO", "USPTO"],
                help="Select which patent databases the agent should search.",
            )
        with col_btn:
            st.markdown("<div style='margin-top:1.6rem;'></div>", unsafe_allow_html=True)
            submitted = st.form_submit_button(
                "Run Analysis →",
                use_container_width=True,
                type="primary",
            )

    return idea.strip(), sources, submitted


# ── Pipeline Step Tracker ──────────────────────────────────────────────────────


_PIPELINE_STEPS = [
    ("01", "Searching Patents",   "Deploying TinyFish browser agent across selected databases"),
    ("02", "Extracting Data",     "Normalising and deduplicating retrieved patent records"),
    ("03", "Analysing Risk",      "Running AI-powered similarity and claim proximity analysis"),
    ("04", "Generating Report",   "Synthesising IP risk assessment and filing recommendation"),
]

_STEP_STATUS_STYLES = {
    "done":    ("✓", "#16a34a", "#f0fdf4", "#bbf7d0"),
    "active":  ("◉", _BRAND_BLUE, "#eff6ff", "#bfdbfe"),
    "pending": ("○", _TEXT_MUTED, "#f8fafc", _BORDER),
    "error":   ("✗", "#dc2626", "#fef2f2", "#fecaca"),
}


def render_pipeline_tracker(
    current_step: int,
    statuses: dict[int, str] | None = None,
) -> None:
    """
    Render a horizontal pipeline step tracker (1-indexed) with connecting
    progress bar and pulsing active state indicator.

    Args:
        current_step: The step currently executing (1–4).
        statuses:     Optional override dict {step_index: "done"|"active"|"error"}.
    """
    statuses = statuses or {}
    n = len(_PIPELINE_STEPS)

    # Compute overall progress percentage for the connector bar
    done_count = sum(
        1 for i in range(1, n + 1)
        if (statuses.get(i) or ("done" if i < current_step else "active" if i == current_step else "pending")) == "done"
    )
    progress_pct = int((done_count / (n - 1)) * 100) if n > 1 else 100

    # Outer wrapper with relative positioning for the connecting line
    steps_html = ""
    for i, (num, label, detail) in enumerate(_PIPELINE_STEPS, start=1):
        if i in statuses:
            state = statuses[i]
        elif i < current_step:
            state = "done"
        elif i == current_step:
            state = "active"
        else:
            state = "pending"

        icon, text_color, bg, border = _STEP_STATUS_STYLES[state]

        # Active step gets a pulsing ring via outline
        active_style = (
            "box-shadow:0 0 0 3px #bfdbfe, 0 0 12px rgba(26,86,219,0.15);"
            if state == "active" else ""
        )

        steps_html += f"""
        <div style="flex:1;text-align:center;position:relative;z-index:1;">
            <div style="
                background:{bg}; border:2px solid {border};
                border-radius:12px; padding:0.8rem 0.5rem 0.7rem;
                {active_style}
                transition:all 0.3s ease;
            ">
                <div style="
                    width:36px;height:36px;border-radius:50%;
                    background:{border};color:white;
                    display:flex;align-items:center;justify-content:center;
                    font-size:1rem;font-weight:800;margin:0 auto 6px;
                    {'animation:pp-pulse 1.5s ease-in-out infinite;' if state == 'active' else ''}
                ">{icon}</div>
                <div style="font-size:0.65rem;color:#64748b;font-weight:700;
                            text-transform:uppercase;letter-spacing:0.07em;">
                    Step {num}
                </div>
                <div style="font-size:0.82rem;color:{text_color};font-weight:800;
                            margin-top:2px;line-height:1.2;">
                    {label}
                </div>
                <div style="font-size:0.68rem;color:{_TEXT_MUTED};margin-top:3px;line-height:1.3;">
                    {detail}
                </div>
            </div>
        </div>
        """
        # Connector arrow (not after last step)
        if i < n:
            connector_colour = "#16a34a" if done_count >= i else (_BRAND_BLUE if state == "active" else "#e2e8f0")
            steps_html += f"""
            <div style="
                width:28px;flex-shrink:0;
                display:flex;align-items:center;justify-content:center;
                font-size:1.2rem;color:{connector_colour};font-weight:700;
                margin-top:-0.5rem;z-index:2;
            ">›</div>
            """

    st.markdown(
        f"""
        <style>
        @keyframes pp-pulse {{
            0%,100% {{ transform:scale(1); opacity:1; }}
            50%      {{ transform:scale(1.12); opacity:0.85; }}
        }}
        </style>
        <div style="
            display:flex;align-items:stretch;gap:0;
            margin-bottom:1rem;
        ">
            {steps_html}
        </div>
        <!-- Overall progress bar -->
        <div style="background:#f1f5f9;border-radius:9999px;height:4px;margin-bottom:1rem;overflow:hidden;">
            <div style="
                background:linear-gradient(90deg,{_BRAND_BLUE},{_BRAND_BLUE}88);
                width:{progress_pct}%;height:100%;border-radius:9999px;
                transition:width 0.5s ease;
            "></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_step_status(message: str, source: str = "") -> None:
    """Inline status message with spinner aesthetic."""
    source_tag = (
        f"<span style='background:#eff6ff;color:{_BRAND_BLUE};border-radius:4px;"
        f"padding:1px 6px;font-size:0.72rem;font-weight:600;'>{source}</span> "
        if source else ""
    )
    st.markdown(
        f"""
        <div style="
            display:flex; align-items:center; gap:0.5rem;
            background:{_SURFACE}; border:1px solid {_BORDER};
            border-radius:8px; padding:0.6rem 0.9rem;
            font-size:0.88rem; color:#1e293b; margin:0.4rem 0;
        ">
            <span style="font-size:1rem;">⟳</span>
            {source_tag}<span>{message}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Risk Gauge ─────────────────────────────────────────────────────────────────


def render_risk_gauge(score: int, tier: str) -> None:
    """
    Render a striking risk gauge:
      - Large coloured score number centred in a tinted card
      - Gradient progress bar below the score
      - Tier pill badge

    Args:
        score: Integer 0–100.
        tier:  LOW | MEDIUM | HIGH | CRITICAL
    """
    palette = _RISK_PALETTE.get(tier, _RISK_PALETTE["MEDIUM"])
    pct = max(0, min(100, score))
    track_gradient = (
        "linear-gradient(90deg, #22c55e 0%, #f59e0b 40%, #f97316 65%, #ef4444 100%)"
    )

    st.markdown(
        f"""
        <div style="
            background:{palette['bg']};
            border:2px solid {palette['border']};
            border-radius:14px;
            padding:1.2rem 1rem 1rem;
            text-align:center;
            margin-bottom:0.5rem;
        ">
            <!-- Label -->
            <div style="font-size:0.65rem;color:{_TEXT_MUTED};font-weight:700;
                        text-transform:uppercase;letter-spacing:0.1em;margin-bottom:4px;">
                IP Risk Score
            </div>

            <!-- Giant score number -->
            <div style="
                font-size:4rem; font-weight:900;
                color:{palette['text']}; line-height:1;
            ">{score}</div>
            <div style="font-size:0.85rem;color:{_TEXT_MUTED};font-weight:500;margin-bottom:8px;">
                out of 100
            </div>

            <!-- Tier badge -->
            <div style="
                display:inline-flex;align-items:center;gap:6px;
                background:white;border:1.5px solid {palette['border']};
                color:{palette['text']};border-radius:9999px;
                padding:3px 14px;font-weight:800;font-size:0.88rem;
                margin-bottom:10px;
            ">
                <span style="width:8px;height:8px;border-radius:50%;
                             background:{palette['dot']};display:inline-block;"></span>
                {tier} RISK
            </div>

            <!-- Gradient bar -->
            <div style="position:relative;height:10px;border-radius:9px;
                        background:{track_gradient};opacity:0.22;"></div>
            <div style="position:relative;height:10px;border-radius:9px;
                        background:{track_gradient};width:{pct}%;
                        margin-top:-10px;"></div>
            <div style="display:flex;justify-content:space-between;
                        font-size:0.62rem;color:{_TEXT_MUTED};margin-top:3px;">
                <span>0</span><span>50</span><span>100</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Recommendation Banner ──────────────────────────────────────────────────────


def render_recommendation_banner(recommendation: str, confidence: str = "") -> None:
    """
    Full-width prominent recommendation banner.
    The recommendation verb (FILE / MODIFY & FILE / DO NOT FILE) is displayed
    in large bold text with colour-coded card styling and optional confidence tag.
    """
    palette = _RECOMMENDATION_PALETTE.get(recommendation, _RECOMMENDATION_PALETTE["MODIFY"])

    conf_tag = ""
    if confidence:
        conf_bg = {"HIGH": "#dcfce7", "MEDIUM": "#fef9c3", "LOW": "#fee2e2"}.get(confidence, "#f3f4f6")
        conf_fg = {"HIGH": "#15803d", "MEDIUM": "#92400e", "LOW": "#991b1b"}.get(confidence, "#374151")
        conf_tag = (
            f"<span style='background:{conf_bg};color:{conf_fg};"
            f"border-radius:6px;padding:3px 10px;font-size:0.78rem;font-weight:700;"
            f"margin-left:0.5rem;vertical-align:middle;'>{confidence} CONFIDENCE</span>"
        )

    st.markdown(
        f"""
        <div style="
            background:{palette['bg']};
            border:2.5px solid {palette['border']};
            border-radius:14px;
            padding:1.3rem 1.6rem;
        ">
            <!-- Eyebrow label -->
            <div style="font-size:0.65rem;color:{_TEXT_MUTED};font-weight:700;
                        text-transform:uppercase;letter-spacing:0.1em;margin-bottom:6px;">
                Filing Recommendation
            </div>

            <!-- Icon + big label row -->
            <div style="display:flex;align-items:center;gap:0.7rem;">
                <span style="font-size:2.6rem;line-height:1;">{palette['icon']}</span>
                <div>
                    <div style="font-size:2rem;font-weight:900;color:{palette['text']};
                                line-height:1.05;letter-spacing:-0.02em;">
                        {palette['label']}{conf_tag}
                    </div>
                </div>
            </div>

            <!-- Subtle divider + helper text -->
            <div style="border-top:1px solid {palette['border']}44;margin-top:0.8rem;
                        padding-top:0.6rem;font-size:0.8rem;color:{palette['text']}bb;
                        font-weight:500;">
                {"Proceed with patent filing — prior art risk is low." if recommendation == "FILE"
                 else "Rework claim language before filing to avoid overlap." if recommendation == "MODIFY"
                 else "High prior art similarity — reconsider filing without significant redesign."}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Risk Level Badge ───────────────────────────────────────────────────────────


def render_risk_badge(risk_level: str) -> None:
    """Small inline risk tier badge (used in legacy result_view calls)."""
    palette = _RISK_PALETTE.get(risk_level, {"bg": "#f3f4f6", "border": "#9ca3af", "text": "#374151", "dot": "#6b7280"})
    st.markdown(
        f"""
        <div style="
            display:inline-flex; align-items:center; gap:6px;
            background:{palette['bg']}; border:1.5px solid {palette['border']};
            color:{palette['text']}; border-radius:9999px;
            padding:4px 14px; font-weight:700; font-size:0.95rem;
        ">
            <span style="width:8px;height:8px;border-radius:50%;
                         background:{palette['dot']};display:inline-block;"></span>
            {risk_level}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_recommendation_badge(recommendation: str) -> None:
    """Small inline recommendation badge."""
    palette = _RECOMMENDATION_PALETTE.get(recommendation, {"bg": "#f3f4f6", "border": "#9ca3af", "text": "#374151", "icon": "—", "label": recommendation})
    st.markdown(
        f"""
        <div style="
            display:inline-flex; align-items:center; gap:6px;
            background:{palette['bg']}; border:1.5px solid {palette['border']};
            color:{palette['text']}; border-radius:9999px;
            padding:4px 14px; font-weight:700; font-size:0.95rem;
        ">
            {palette['icon']} {palette['label']}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Notification helpers ───────────────────────────────────────────────────────


def render_info(message: str) -> None:
    st.info(message, icon="ℹ️")


def render_error(message: str) -> None:
    st.error(message, icon="🚨")


def render_warning(message: str) -> None:
    st.warning(message, icon="⚠️")


def render_success(message: str) -> None:
    st.success(message, icon="✅")


def render_progress(message: str, step: int, total: int) -> None:
    st.progress(step / total, text=f"**{message}**")


# ── Concept tag HTML helper ────────────────────────────────────────────────────


def concept_tags_html(concepts: list[str], colour: str = "blue") -> str:
    """Return an HTML string of chip tags for a list of concept strings."""
    cls_map = {"red": "red", "green": "green", "amber": "amber"}
    extra_cls = cls_map.get(colour, "")
    tags = "".join(
        f'<span class="concept-tag {extra_cls}">{c}</span>'
        for c in concepts
        if c.strip()
    )
    return f'<div style="margin-top:4px; line-height:2;">{tags}</div>' if tags else ""


# ── Landing page features ──────────────────────────────────────────────────────


def render_landing() -> None:
    """Hero + feature cards for the empty/landing state."""
    st.markdown(
        f"""
        <div style="
            text-align:center; padding:2rem 1rem 1.5rem;
            background:linear-gradient(135deg,#f0f7ff 0%,#fafbff 100%);
            border-radius:16px; margin-bottom:2rem;
            border:1px solid {_BORDER};
        ">
            <div style="font-size:1.1rem;color:{_TEXT_MUTED};margin-bottom:0.4rem;">
                The world's first
            </div>
            <div style="font-size:2rem;font-weight:900;color:{_BRAND_DARK};line-height:1.1;">
                Autonomous Patent Intelligence Platform
            </div>
            <div style="font-size:1rem;color:#475569;margin-top:0.6rem;max-width:520px;margin-left:auto;margin-right:auto;">
                Enter your invention idea above. PatentPilot AI will autonomously
                browse Google Patents, WIPO, and USPTO, extract prior art, and
                deliver a professional IP risk assessment in minutes.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    _feature_card(c1, "🤖", "Autonomous Agent", "TinyFish browser agent navigates live patent databases — no stale snapshots, no rate limits.")
    _feature_card(c2, "🔬", "Prior Art Analysis", "GPT-4o examines claim proximity, overlapping concepts, and differentiators for every retrieved patent.")
    _feature_card(c3, "⚖️", "IP Risk Report", "Receive a FILE / MODIFY / AVOID recommendation with a 0–100 risk score and actionable claim strategy.")


def _feature_card(col: Any, icon: str, title: str, body: str) -> None:
    with col:
        st.markdown(
            f"""
            <div style="
                background:white; border:1.5px solid {_BORDER};
                border-radius:12px; padding:1.2rem;
                height:100%;
            ">
                <div style="font-size:1.8rem;">{icon}</div>
                <div style="font-weight:700;font-size:0.95rem;color:{_BRAND_DARK};margin:0.4rem 0 0.3rem;">
                    {title}
                </div>
                <div style="font-size:0.82rem;color:#64748b;line-height:1.5;">{body}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
