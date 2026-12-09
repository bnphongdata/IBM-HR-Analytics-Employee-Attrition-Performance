"""Interactive Executive HR Attrition & Financial Exposure Dashboard (Streamlit + Plotly).

Styled with a Finexy-inspired Bento architecture (Warm Alabaster canvas, Obsidian
charcoal anchor, Vibrant Coral-Orange hero focal accents, and crisp white cards).

Author: Bùi Nhất Phong | bnphongdata
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from hr_analytics.stats_helpers import wilson_ci

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DUCKDB_PATH = PROJECT_ROOT / "data" / "gold" / "hr_analytics.duckdb"
STATS_JSON_PATH = PROJECT_ROOT / "reports" / "outputs" / "statistical_summary.json"

# Finexy Bento Palette
CANVAS_BG = "#F4F4F5"
CARD_BG = "#FFFFFF"
SUBCARD_BG = "#F7F7F8"
BORDER_COLOR = "#E5E7EB"
OBSIDIAN = "#1A1A1A"
CORAL = "#F05A28"
CORAL_LIGHT = "#FB713A"
EMERALD = "#10B981"
AMBER = "#F59E0B"
SLATE = "#6B7280"
TEXT_PRIMARY = "#111827"
TEXT_MUTED = "#6B7280"

FINEXY_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif;
    color: #111827;
}
.stApp {
    background-color: #F4F4F5;
}
.block-container {
    padding-top: 1.25rem;
    padding-bottom: 2rem;
    max-width: 1380px;
}
[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #E5E7EB;
}
.finexy-topbar {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 999px;
    padding: 10px 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 18px;
    box-shadow: 0 1px 3px rgba(17,24,39,0.03);
}
.finexy-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 800;
    font-size: 1.05rem;
    color: #111827;
}
.finexy-logo-dot {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: linear-gradient(135deg, #FB713A 0%, #E84C1E 100%);
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 0.9rem;
}
.finexy-user-pill {
    display: flex;
    align-items: center;
    gap: 10px;
    background: #F7F7F8;
    border: 1px solid #E5E7EB;
    border-radius: 999px;
    padding: 5px 14px 5px 8px;
}
.finexy-avatar {
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: #1A1A1A;
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
    font-size: 0.72rem;
}
.finexy-greeting {
    margin: 4px 0 14px 2px;
}
.finexy-greeting h1 {
    font-size: 1.75rem;
    font-weight: 700;
    color: #111827;
    margin: 0;
    letter-spacing: -0.02em;
}
.finexy-greeting p {
    font-size: 0.88rem;
    color: #6B7280;
    margin: 3px 0 0 0;
}
.bento-card {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 20px;
    padding: 18px 20px;
    box-shadow: 0 1px 3px rgba(17,24,39,0.03);
}
.bento-subcard {
    background: #F7F7F8;
    border: 1px solid #ECEEF0;
    border-radius: 16px;
    padding: 14px 16px;
}
.bento-hero-coral {
    background: linear-gradient(135deg, #FB713A 0%, #EA4F20 100%);
    border: 1px solid #EA4F20;
    border-radius: 16px;
    padding: 16px 18px;
    color: #FFFFFF;
}
.bento-label {
    font-size: 0.82rem;
    font-weight: 600;
    color: #6B7280;
    margin-bottom: 6px;
}
.bento-hero-coral .bento-label {
    color: rgba(255,255,255,0.92);
}
.bento-val-lg {
    font-size: 1.85rem;
    font-weight: 800;
    color: #111827;
    letter-spacing: -0.02em;
    line-height: 1.15;
}
.bento-val-md {
    font-size: 1.5rem;
    font-weight: 800;
    color: #111827;
    letter-spacing: -0.02em;
    line-height: 1.15;
}
.bento-hero-coral .bento-val-md {
    color: #FFFFFF;
}
.pill-green {
    display: inline-block;
    background: #DCFCE7;
    color: #15803D;
    border-radius: 999px;
    padding: 2px 8px;
    font-size: 0.72rem;
    font-weight: 700;
}
.pill-red {
    display: inline-block;
    background: #FEE2E2;
    color: #DC2626;
    border-radius: 999px;
    padding: 2px 8px;
    font-size: 0.72rem;
    font-weight: 700;
}
.pill-white {
    display: inline-block;
    background: rgba(255,255,255,0.22);
    color: #FFFFFF;
    border-radius: 999px;
    padding: 2px 8px;
    font-size: 0.72rem;
    font-weight: 700;
}
.wallet-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
    margin-top: 14px;
}
.wallet-box {
    background: #F7F7F8;
    border: 1px solid #ECEEF0;
    border-radius: 14px;
    padding: 11px 12px;
}
.wallet-title {
    font-size: 0.78rem;
    font-weight: 700;
    color: #111827;
}
.wallet-num {
    font-size: 1.05rem;
    font-weight: 800;
    color: #111827;
    margin-top: 4px;
}
.wallet-sub {
    font-size: 0.68rem;
    color: #6B7280;
    margin-top: 2px;
}
.limit-track {
    width: 100%;
    height: 12px;
    border-radius: 999px;
    background: repeating-linear-gradient(
        -45deg,
        #E5E7EB,
        #E5E7EB 5px,
        #F3F4F6 5px,
        #F3F4F6 10px
    );
    overflow: hidden;
    margin: 12px 0 8px 0;
}
.limit-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #F05A28 0%, #FB713A 100%);
}
.hotspot-pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-top: 12px;
}
.hotspot-dark {
    background: linear-gradient(145deg, #242424 0%, #121212 100%);
    color: #FFFFFF;
    border-radius: 18px;
    padding: 16px;
}
.hotspot-coral {
    background: linear-gradient(145deg, #FB713A 0%, #EA4F20 100%);
    color: #FFFFFF;
    border-radius: 18px;
    padding: 16px;
}
.hotspot-badge {
    display: inline-block;
    background: rgba(255,255,255,0.18);
    color: #FFFFFF;
    font-size: 0.68rem;
    font-weight: 700;
    border-radius: 999px;
    padding: 2px 8px;
    margin-bottom: 10px;
}
.hotspot-rate {
    font-size: 1.65rem;
    font-weight: 800;
    line-height: 1.1;
}
.hotspot-meta {
    font-size: 0.75rem;
    color: rgba(255,255,255,0.82);
    margin-top: 6px;
}
/* Pill Tabs matching Finexy nav */
div[data-baseweb="tab-list"] {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 999px;
    padding: 5px;
    gap: 4px;
    width: fit-content;
    margin-bottom: 14px;
}
button[data-baseweb="tab"] {
    border-radius: 999px !important;
    padding: 6px 18px !important;
    font-weight: 600 !important;
    font-size: 0.86rem !important;
    color: #6B7280 !important;
    border: none !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    background-color: #1A1A1A !important;
    color: #FFFFFF !important;
}
div[data-baseweb="tab-highlight"] {
    display: none !important;
}
</style>
"""


@st.cache_data(ttl=3600)
def load_gold_mart() -> pd.DataFrame:
    """Load analytical employee snapshot mart from Gold DuckDB."""
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        return con.execute("SELECT * FROM vw_employee_attrition_mart").fetchdf()
    finally:
        con.close()


@st.cache_data(ttl=3600)
def load_statistical_summary() -> dict[str, Any]:
    """Load veteran statistical analysis outputs JSON."""
    with STATS_JSON_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def build_filtered_frame(
    df: pd.DataFrame,
    departments: list[str],
    job_roles: list[str],
    over_time_opts: list[str],
    job_levels: list[int],
) -> pd.DataFrame:
    """Apply sidebar dimensional filters safely."""
    mask = (
        df["department"].isin(departments)
        & df["job_role"].isin(job_roles)
        & df["over_time"].isin(over_time_opts)
        & df["job_level"].isin(job_levels)
    )
    return df.loc[mask].copy()


def _plotly_defaults(fig: go.Figure, height: int = 340) -> go.Figure:
    """Apply clean Finexy card styling to Plotly charts."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin={"l": 16, "r": 16, "t": 44, "b": 20},
        font={"family": "Plus Jakarta Sans, Segoe UI, sans-serif", "color": TEXT_PRIMARY, "size": 12},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1.0},
    )
    fig.update_yaxes(gridcolor="#F3F4F6", zerolinecolor="#E5E7EB")
    fig.update_xaxes(showgrid=False)
    return fig


def _dept_wallet_html(filtered: pd.DataFrame) -> str:
    """Render 3 department mini-cards mirroring Finexy Wallets."""
    depts = [("Research & Development", "R&D"), ("Sales", "Sales"), ("Human Resources", "HR")]
    boxes = []
    for full_name, short_name in depts:
        sub = filtered[filtered["department"] == full_name]
        hc = len(sub)
        lv = int(sub["attrition_flag"].sum()) if hc > 0 else 0
        rate = (lv / hc * 100.0) if hc > 0 else 0.0
        status_cls = "color:#15803D;" if rate < 16.12 else ("color:#D97706;" if rate < 22.0 else "color:#DC2626;")
        status_txt = "Stable" if rate < 16.12 else ("Elevated" if rate < 22.0 else "Watch")
        boxes.append(
            f"<div class='wallet-box'>"
            f"<div class='wallet-title'>{short_name} <span style='color:#6B7280;font-weight:500;'>({hc})</span></div>"
            f"<div class='wallet-num'>{rate:.1f}%</div>"
            f"<div class='wallet-sub'>{lv} exits · <span style='{status_cls}font-weight:700;'>{status_txt}</span></div>"
            f"</div>"
        )
    return f"<div class='wallet-grid'>{''.join(boxes)}</div>"


def render_finexy_overview(
    filtered: pd.DataFrame,
    multiplier: float,
    baseline_rate: float,
) -> None:
    """Render the Finexy-inspired Bento Executive Overview."""
    headcount = len(filtered)
    leavers = int(filtered["attrition_flag"].sum())
    attr_rate = (leavers / headcount * 100.0) if headcount > 0 else 0.0
    annual_payroll = float(filtered["annual_income"].sum())
    est_cost = float(filtered.loc[filtered["attrition_flag"] == 1, "annual_income"].sum() * multiplier)

    ot_sub = filtered[filtered["over_time_flag"] == 1]
    no_ot_sub = filtered[filtered["over_time_flag"] == 0]
    ot_rate = (ot_sub["attrition_flag"].mean() * 100.0) if len(ot_sub) > 0 else 0.0
    no_ot_rate = (no_ot_sub["attrition_flag"].mean() * 100.0) if len(no_ot_sub) > 0 else 0.0

    early_sub = filtered[filtered["years_at_company"] < 2]
    early_rate = (early_sub["attrition_flag"].mean() * 100.0) if len(early_sub) > 0 else 0.0

    eq0_sub = filtered[filtered["stock_option_level"] == 0]
    eq0_rate = (eq0_sub["attrition_flag"].mean() * 100.0) if len(eq0_sub) > 0 else 0.0

    leaver_med = float(filtered.loc[filtered["attrition_flag"] == 1, "monthly_income"].median()) if leavers > 0 else 0.0
    active_med = float(filtered.loc[filtered["attrition_flag"] == 0, "monthly_income"].median()) if (headcount - leavers) > 0 else 0.0
    pay_gap = leaver_med - active_med

    # ROW 1: 3-Column Bento Grid
    c_left, c_mid, c_right = st.columns([1.05, 1.0, 1.25], gap="medium")

    with c_left:
        delta_pp = attr_rate - baseline_rate * 100.0
        pill_cls = "pill-red" if delta_pp > 0 else "pill-green"
        st.markdown(
            f"""
            <div class="bento-card" style="height: 100%;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <div class="bento-label">Modeled Replacement Exposure ({multiplier:.2f}x)</div>
                    <span class="{pill_cls}">{delta_pp:+.1f} pp vs Co.</span>
                </div>
                <div class="bento-val-lg">${est_cost:,.0f}</div>
                <div style="font-size:0.78rem;color:#6B7280;margin-top:4px;">
                    Annual Payroll: <b>${annual_payroll:,.0f}</b> · <b>{leavers}</b> of <b>{headcount:,}</b> exits ({attr_rate:.2f}%)
                </div>
                <div style="font-size:0.76rem;font-weight:700;color:#111827;margin-top:14px;">
                    Departments <span style="color:#6B7280;font-weight:500;">| 3 Business Units</span>
                </div>
                {_dept_wallet_html(filtered)}
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c_mid:
        r1a, r1b = st.columns(2, gap="small")
        with r1a:
            st.markdown(
                f"""
                <div class="bento-hero-coral" style="margin-bottom:10px;">
                    <div class="bento-label">OverTime Attrition</div>
                    <div class="bento-val-md">{ot_rate:.1f}%</div>
                    <div style="margin-top:8px;"><span class="pill-white">+{ot_rate - no_ot_rate:.1f} pp vs No-OT</span></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with r1b:
            st.markdown(
                f"""
                <div class="bento-subcard" style="margin-bottom:10px;background:#FFFFFF;border:1px solid #E5E7EB;">
                    <div class="bento-label">Early-Tenure (&lt;2y)</div>
                    <div class="bento-val-md">{early_rate:.1f}%</div>
                    <div style="margin-top:8px;"><span class="pill-red">{int(early_sub['attrition_flag'].sum())}/{len(early_sub)} exits</span></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        r2a, r2b = st.columns(2, gap="small")
        with r2a:
            st.markdown(
                f"""
                <div class="bento-subcard" style="background:#FFFFFF;border:1px solid #E5E7EB;">
                    <div class="bento-label">Zero Equity (L0)</div>
                    <div class="bento-val-md">{eq0_rate:.1f}%</div>
                    <div style="margin-top:8px;"><span class="pill-red">n={len(eq0_sub)} no grants</span></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with r2b:
            st.markdown(
                f"""
                <div class="bento-subcard" style="background:#FFFFFF;border:1px solid #E5E7EB;">
                    <div class="bento-label">Leaver Median Pay</div>
                    <div class="bento-val-md">${leaver_med:,.0f}</div>
                    <div style="margin-top:8px;"><span class="pill-red">${pay_gap:+,.0f} vs Active</span></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with c_right:
        lvl_agg = (
            filtered.groupby("job_level", as_index=False)
            .agg(
                active=("attrition_flag", lambda s: int((s == 0).sum())),
                leavers=("attrition_flag", "sum"),
            )
            .sort_values("job_level")
        )
        lvl_agg["label"] = lvl_agg["job_level"].map({1: "L1", 2: "L2", 3: "L3", 4: "L4", 5: "L5"})

        fig_stack = go.Figure()
        fig_stack.add_trace(
            go.Bar(
                name="Active Retained",
                x=lvl_agg["label"],
                y=lvl_agg["active"],
                marker_color=OBSIDIAN,
                marker_cornerradius=6,
            )
        )
        fig_stack.add_trace(
            go.Bar(
                name="Attrition Leavers",
                x=lvl_agg["label"],
                y=lvl_agg["leavers"],
                marker_color=CORAL,
                marker_cornerradius=6,
            )
        )
        fig_stack.update_layout(
            barmode="stack",
            title="Workforce Split by Job Level (Active vs. Leavers)",
        )
        st.plotly_chart(_plotly_defaults(fig_stack, 268), use_container_width=True)

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    # ROW 2: Asymmetric Bento Grid (Left Limit + 2 Hotspot Cards | Right Searchable Scorecard)
    b_left, b_right = st.columns([1.05, 2.25], gap="medium")

    with b_left:
        target_cap_pct = 12.0
        fill_pct = min(100.0, (attr_rate / 25.0) * 100.0)
        l1_ot = filtered[(filtered["job_level"] == 1) & (filtered["over_time_flag"] == 1)]
        l1_ot_rate = (l1_ot["attrition_flag"].mean() * 100.0) if len(l1_ot) > 0 else 0.0
        ten_ot = filtered[(filtered["years_at_company"] < 2) & (filtered["over_time_flag"] == 1)]
        ten_ot_rate = (ten_ot["attrition_flag"].mean() * 100.0) if len(ten_ot) > 0 else 0.0

        st.markdown(
            f"""
            <div class="bento-card">
                <div class="bento-label" style="color:#111827;font-size:0.95rem;">Attrition vs. Board Target Cap</div>
                <div class="limit-track">
                    <div class="limit-fill" style="width:{fill_pct:.1f}%;"></div>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:0.78rem;">
                    <span><b>{attr_rate:.2f}%</b> observed ({leavers} exits)</span>
                    <span style="color:#6B7280;">Target Cap: <b>{target_cap_pct:.1f}%</b></span>
                </div>
                <div style="font-size:0.92rem;font-weight:700;color:#111827;margin-top:18px;">
                    Priority Intervention Hotspots
                </div>
                <div class="hotspot-pair">
                    <div class="hotspot-dark">
                        <span class="hotspot-badge">Hotspot #1 · OT Cap</span>
                        <div class="hotspot-rate">{l1_ot_rate:.1f}%</div>
                        <div class="hotspot-meta"><b>L1 + OverTime</b><br/>{int(l1_ot['attrition_flag'].sum())}/{len(l1_ot)} exits</div>
                    </div>
                    <div class="hotspot-coral">
                        <span class="hotspot-badge">Hotspot #2 · Onboarding</span>
                        <div class="hotspot-rate">{ten_ot_rate:.1f}%</div>
                        <div class="hotspot-meta"><b>0-1y + OverTime</b><br/>{int(ten_ot['attrition_flag'].sum())}/{len(ten_ot)} exits</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with b_right:
        st.markdown(
            "<div class='bento-card' style='padding-bottom:10px;'>"
            "<div style='font-size:0.98rem;font-weight:700;color:#111827;margin-bottom:4px;'>"
            "Role Risk & Replacement Exposure Scorecard</div>"
            "<div style='font-size:0.78rem;color:#6B7280;margin-bottom:8px;'>"
            "Searchable segment audit with 95% Wilson CIs, OverTime prevalence & SHRM/Gallup exposure</div>",
            unsafe_allow_html=True,
        )
        search_q = st.text_input("Search Job Role", value="", placeholder="Filter role (e.g. Sales, Lab, Manager)...", label_visibility="collapsed")
        role_agg = (
            filtered.groupby("job_role", as_index=False)
            .agg(
                Headcount=("headcount", "sum"),
                Leavers=("attrition_flag", "sum"),
                OverTime_Share=("over_time_flag", "mean"),
                Median_Pay=("monthly_income", "median"),
                Leaver_Annual=("annual_income", lambda s: float(s[filtered.loc[s.index, "attrition_flag"] == 1].sum())),
            )
        )
        role_agg["Attrition %"] = (role_agg["Leavers"] / role_agg["Headcount"]) * 100.0
        role_agg["OverTime %"] = role_agg["OverTime_Share"] * 100.0
        role_agg["Exposure ($)"] = role_agg["Leaver_Annual"] * multiplier
        ci_vals = [wilson_ci(int(r.Leavers), int(r.Headcount)) for r in role_agg.itertuples()]
        role_agg["Wilson 95% CI"] = [f"[{lo*100:.1f}%, {hi*100:.1f}%]" for _, lo, hi in ci_vals]
        role_agg["Status"] = np.where(
            role_agg["Attrition %"] >= 23.0,
            "🔴 Critical",
            np.where(role_agg["Attrition %"] >= 16.12, "🟠 Elevated", "🟢 Stable"),
        )
        if search_q.strip():
            role_agg = role_agg[role_agg["job_role"].str.contains(search_q.strip(), case=False, na=False)]
        role_agg = role_agg.sort_values("Exposure ($)", ascending=False)

        display_df = role_agg[
            ["job_role", "Headcount", "Leavers", "Attrition %", "Wilson 95% CI", "OverTime %", "Median_Pay", "Exposure ($)", "Status"]
        ].rename(columns={"job_role": "Job Role", "Median_Pay": "Median Pay ($)"})

        st.dataframe(
            display_df.style.format(
                {
                    "Attrition %": "{:.2f}%",
                    "OverTime %": "{:.1f}%",
                    "Median Pay ($)": "${:,.0f}",
                    "Exposure ($)": "${:,.0f}",
                }
            ),
            use_container_width=True,
            hide_index=True,
            height=248,
        )
        st.markdown("</div>", unsafe_allow_html=True)


def render_drivers_tab(filtered: pd.DataFrame, baseline_rate: float) -> None:
    """Render OverTime x JobLevel / Tenure Heatmaps and Business Travel breakdown."""
    c1, c2 = st.columns(2, gap="medium")

    with c1:
        piv_jl = (
            filtered.pivot_table(index="over_time", columns="job_level", values="attrition_flag", aggfunc="mean") * 100.0
        )
        fig_hm1 = px.imshow(
            piv_jl,
            text_auto=".1f",
            color_continuous_scale=["#F7F7F8", "#FDBA74", CORAL, "#991B1B"],
            labels={"x": "Job Level", "y": "OverTime", "color": "Attrition %"},
            title="Attrition Rate (%) Heatmap: OverTime x Job Level",
        )
        st.plotly_chart(_plotly_defaults(fig_hm1, 370), use_container_width=True)

    with c2:
        piv_tb = (
            filtered.pivot_table(index="over_time", columns="tenure_band", values="attrition_flag", aggfunc="mean") * 100.0
        )
        ordered_cols = [c for c in ["0-1 yrs", "2-4 yrs", "5-9 yrs", "10+ yrs"] if c in piv_tb.columns]
        piv_tb = piv_tb[ordered_cols]
        fig_hm2 = px.imshow(
            piv_tb,
            text_auto=".1f",
            color_continuous_scale=["#F7F7F8", "#FDBA74", CORAL, "#991B1B"],
            labels={"x": "Tenure Band", "y": "OverTime", "color": "Attrition %"},
            title="Attrition Rate (%) Heatmap: OverTime x Tenure Band",
        )
        st.plotly_chart(_plotly_defaults(fig_hm2, 370), use_container_width=True)

    travel_agg = filtered.groupby("business_travel", as_index=False).agg(
        headcount=("headcount", "sum"),
        leavers=("attrition_flag", "sum"),
    )
    travel_agg["attrition_rate_pct"] = travel_agg["leavers"] / travel_agg["headcount"] * 100.0
    travel_agg["bar_color"] = np.where(travel_agg["attrition_rate_pct"] > baseline_rate * 100.0, CORAL, OBSIDIAN)
    fig_trv = px.bar(
        travel_agg.sort_values("attrition_rate_pct", ascending=False),
        x="business_travel",
        y="attrition_rate_pct",
        text=travel_agg.sort_values("attrition_rate_pct", ascending=False)["attrition_rate_pct"].map(lambda v: f"{v:.1f}%"),
        color="business_travel",
        color_discrete_map={
            "Travel_Frequently": CORAL,
            "Travel_Rarely": OBSIDIAN,
            "Non-Travel": SLATE,
        },
        labels={"business_travel": "Business Travel", "attrition_rate_pct": "Attrition Rate (%)"},
        title="Attrition Rate (%) by Business Travel Frequency",
    )
    fig_trv.add_hline(y=baseline_rate * 100.0, line_dash="dash", line_color=SLATE)
    fig_trv.update_layout(showlegend=False)
    st.plotly_chart(_plotly_defaults(fig_trv, 330), use_container_width=True)


def render_survival_and_causal_tab(stats_data: dict[str, Any]) -> None:
    """Render Kaplan-Meier Survival curves, Kitagawa Mix-Shift, and Logistic Odds Ratios."""
    c1, c2 = st.columns(2, gap="medium")

    with c1:
        km_ot = stats_data["survival_analysis"]["by_over_time"]
        fig_km = go.Figure()
        for grp, color in [("No", OBSIDIAN), ("Yes", CORAL)]:
            curve = pd.DataFrame(km_ot["curves"][grp]["curve"])
            fig_km.add_trace(
                go.Scatter(
                    x=curve["time"],
                    y=curve["survival"] * 100.0,
                    mode="lines",
                    name=f"OverTime = {grp}",
                    line={"color": color, "width": 3, "shape": "hv"},
                )
            )
        fig_km.update_layout(
            title=f"Kaplan-Meier Snapshot Retention (Log-Rank p={km_ot['logrank_test']['p_value']:.2e})",
            xaxis_title="Years at Company",
            yaxis_title="Retention Probability (%)",
            yaxis_range=[0, 105],
        )
        st.plotly_chart(_plotly_defaults(fig_km, 410), use_container_width=True)

    with c2:
        kit = next(c for c in stats_data["kitagawa_confounding"]["comparisons"] if c["id"] == "department_by_job_level")
        fig_kit = go.Figure(
            data=[
                go.Bar(
                    x=["Total Gap (Sales - R&D)", "Pure Rate Effect", "JobLevel Mix-Shift"],
                    y=[kit["total_change"] * 100, kit["pure_rate_effect"] * 100, kit["mix_shift_effect"] * 100],
                    marker_color=[OBSIDIAN, CORAL, SLATE],
                    marker_cornerradius=6,
                    text=[
                        f"{kit['total_change']*100:+.2f} pp",
                        f"{kit['pure_rate_effect']*100:+.2f} pp",
                        f"{kit['mix_shift_effect']*100:+.2f} pp",
                    ],
                    textposition="outside",
                )
            ]
        )
        fig_kit.update_layout(
            title="Kitagawa Mix-Shift: Confounding Suppression in Sales vs. R&D",
            yaxis_title="Attrition Difference (pp)",
        )
        st.plotly_chart(_plotly_defaults(fig_kit, 410), use_container_width=True)

    logit = stats_data["multivariate_modeling"]["statsmodels_logit_hc3"]
    cv = stats_data["multivariate_modeling"]["sklearn_stratified_5fold_cv"]
    coefs = pd.DataFrame(logit["coefficients"])
    coefs = coefs[coefs["feature"] != "const"].sort_values("odds_ratio", ascending=True)
    sig_colors = [
        CORAL if (r["p_value"] < 0.05 and r["odds_ratio"] > 1.0) else (EMERALD if r["p_value"] < 0.05 else SLATE)
        for _, r in coefs.iterrows()
    ]
    fig_or = go.Figure(
        go.Scatter(
            x=coefs["odds_ratio"],
            y=coefs["feature"],
            mode="markers",
            marker={"color": sig_colors, "size": 9},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": coefs["or_ci_high"] - coefs["odds_ratio"],
                "arrayminus": coefs["odds_ratio"] - coefs["or_ci_low"],
            },
        )
    )
    fig_or.add_vline(x=1.0, line_dash="dash", line_color=OBSIDIAN)
    fig_or.update_xaxes(type="log", title="Adjusted Odds Ratio (Log Scale, HC3 Robust 95% CI)")
    fig_or.update_layout(
        title=f"VIF-Clean Multivariate Logit (5-Fold CV ROC-AUC={cv['roc_auc_mean']:.3f}, McFadden R2={logit['pseudo_r2_mcfadden']:.3f})"
    )
    st.plotly_chart(_plotly_defaults(fig_or, 520), use_container_width=True)


def render_forensics_and_pilot_tab(filtered: pd.DataFrame, stats_data: dict[str, Any]) -> None:
    """Render skewed pay/tenure distributions and A/B retention pilot power table."""
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        fig_inc = px.violin(
            filtered,
            x="attrition",
            y="monthly_income",
            color="attrition",
            box=True,
            points=False,
            color_discrete_map={"No": OBSIDIAN, "Yes": CORAL},
            labels={"attrition": "Attrition", "monthly_income": "Monthly Income (USD)"},
            title="Monthly Income Distribution (Attrition No vs. Yes)",
        )
        st.plotly_chart(_plotly_defaults(fig_inc, 400), use_container_width=True)

    with c2:
        fig_ten = px.violin(
            filtered,
            x="attrition",
            y="years_at_company",
            color="attrition",
            box=True,
            points=False,
            color_discrete_map={"No": OBSIDIAN, "Yes": CORAL},
            labels={"attrition": "Attrition", "years_at_company": "Years at Company"},
            title="Tenure Distribution (Attrition No vs. Yes)",
        )
        st.plotly_chart(_plotly_defaults(fig_ten, 400), use_container_width=True)

    pilot = stats_data["retention_pilot_experiment"]
    st.subheader("Retention Pilot Statistical Power & Holdout Design (Alpha=0.05, Power=0.80)")
    st.info(html.unescape(pilot["recommended_design"]))
    st.dataframe(pd.DataFrame(pilot["sample_size_scenarios"]), use_container_width=True, hide_index=True)


def main() -> None:
    """Run the Finexy-styled Streamlit executive dashboard."""
    st.set_page_config(
        page_title="HRPulse | IBM HR Attrition & Exposure Analytics",
        page_icon="🟠",
        layout="wide",
    )
    st.markdown(FINEXY_CSS, unsafe_allow_html=True)

    df = load_gold_mart()
    stats_data = load_statistical_summary()

    with st.sidebar:
        st.markdown("### Executive Filters")
        depts = sorted(df["department"].unique().tolist())
        sel_depts = st.multiselect("Department", depts, default=depts)

        roles = sorted(df["job_role"].unique().tolist())
        sel_roles = st.multiselect("Job Role", roles, default=roles)

        ot_opts = ["Yes", "No"]
        sel_ot = st.multiselect("OverTime", ot_opts, default=ot_opts)

        levels = sorted(df["job_level"].unique().tolist())
        sel_levels = st.multiselect("Job Level", levels, default=levels)

        st.divider()
        st.markdown("### CFO Cost Simulator")
        multiplier = st.slider(
            "SHRM / Gallup Replacement Multiplier",
            min_value=0.50,
            max_value=1.50,
            value=1.00,
            step=0.05,
            help="Assumed replacement cost scenario as a multiple of leaver annual_income.",
        )

    filtered = build_filtered_frame(df, sel_depts, sel_roles, sel_ot, sel_levels)

    # Top Pill Header Bar
    st.markdown(
        """
        <div class="finexy-topbar">
            <div class="finexy-brand">
                <span class="finexy-logo-dot">HR</span>
                <span>HRPulse</span>
            </div>
            <div style="font-size:0.82rem;color:#6B7280;font-weight:600;">
                IBM HR Attrition &amp; Performance · Gold DuckDB Star Schema (N=1,470)
            </div>
            <div class="finexy-user-pill">
                <span class="finexy-avatar">BP</span>
                <div style="line-height:1.15;">
                    <div style="font-size:0.78rem;font-weight:700;color:#111827;">Bùi Nhất Phong</div>
                    <div style="font-size:0.68rem;color:#6B7280;">bnphongdata</div>
                </div>
            </div>
        </div>
        <div class="finexy-greeting">
            <h1>People Analytics Overview</h1>
            <p>Stay on top of attrition risk, monitor overtime exposure, and track retention targets.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if filtered.empty:
        st.warning("No employee records match the selected filters. Adjust sidebar selections.")
        return

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Overview", "Drivers & Equity", "Survival & Causal", "Forensics & Pilot"]
    )
    with tab1:
        render_finexy_overview(filtered, multiplier, float(stats_data["metadata"]["attrition_rate"]))
    with tab2:
        render_drivers_tab(filtered, float(stats_data["metadata"]["attrition_rate"]))
    with tab3:
        render_survival_and_causal_tab(stats_data)
    with tab4:
        render_forensics_and_pilot_tab(filtered, stats_data)

    st.caption(
        "Author: Bùi Nhất Phong (bnphongdata) · Observational associations; "
        "replacement costs reflect SHRM/Gallup benchmark scenarios (0.5x–1.5x annual income), not ledger spend."
    )


if __name__ == "__main__":
    main()
