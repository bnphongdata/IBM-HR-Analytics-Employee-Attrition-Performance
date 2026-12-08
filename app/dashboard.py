"""Interactive Executive HR Attrition & Financial Exposure Dashboard (Streamlit + Plotly).

Author: Bùi Nhất Phong | bnphongdata
"""

from __future__ import annotations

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

# Colorblind-safe Okabe-Ito / Navy-Slate-Amber-Crimson palette
NAVY = "#1B365D"
SLATE = "#4A6572"
AMBER = "#E69F00"
CRIMSON = "#D55E00"
TEAL = "#009E73"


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


def _plotly_layout_defaults(fig: go.Figure, height: int = 440) -> go.Figure:
    """Apply clean publication layout defaults to Plotly figures."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 20, "r": 20, "t": 56, "b": 25},
        font={"family": "Inter, Segoe UI, sans-serif", "color": "#1E293B"},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1.0},
    )
    return fig


def render_overview_tab(filtered: pd.DataFrame, multiplier: float, baseline_rate: float) -> None:
    """Render Role Risk vs. Benchmark Replacement Cost Exposure visualizations."""
    col1, col2 = st.columns(2)

    role_agg = (
        filtered.groupby("job_role", as_index=False)
        .agg(
            headcount=("headcount", "sum"),
            leavers=("attrition_flag", "sum"),
            median_income=("monthly_income", "median"),
            leaver_annual_payroll=("annual_income", lambda s: float(s[filtered.loc[s.index, "attrition_flag"] == 1].sum())),
        )
        .reset_index(drop=True)
    )
    role_agg["attrition_rate_pct"] = (role_agg["leavers"] / role_agg["headcount"]) * 100.0
    role_agg["est_cost_usd"] = role_agg["leaver_annual_payroll"] * multiplier
    role_agg["low_n_flag"] = role_agg["headcount"] < 30

    with col1:
        fig_scatter = px.scatter(
            role_agg,
            x="median_income",
            y="attrition_rate_pct",
            size="est_cost_usd",
            color="attrition_rate_pct",
            text="job_role",
            color_continuous_scale=[NAVY, AMBER, CRIMSON],
            hover_data={
                "headcount": True,
                "leavers": True,
                "median_income": ":$,.0f",
                "est_cost_usd": ":$,.0f",
                "attrition_rate_pct": ":.2f",
            },
            labels={
                "median_income": "Median Monthly Income (USD)",
                "attrition_rate_pct": "Attrition Rate (%)",
                "est_cost_usd": "Modeled Replacement Cost (USD)",
            },
            title=f"Job Role Risk vs. Median Pay (Bubble = {multiplier:.2f}x Cost Exposure)",
        )
        fig_scatter.add_hline(y=baseline_rate * 100.0, line_dash="dash", line_color=SLATE, annotation_text="Company Baseline")
        fig_scatter.update_traces(textposition="top center")
        fig_scatter.update_yaxes(rangemode="tozero")
        st.plotly_chart(_plotly_layout_defaults(fig_scatter, 470), use_container_width=True)

    with col2:
        role_sorted = role_agg.sort_values("est_cost_usd", ascending=True)
        fig_cost = px.bar(
            role_sorted,
            x="est_cost_usd",
            y="job_role",
            orientation="h",
            color="attrition_rate_pct",
            color_continuous_scale=[NAVY, AMBER, CRIMSON],
            text=role_sorted["est_cost_usd"].map(lambda v: f"${v / 1e6:.2f}M"),
            hover_data={"headcount": True, "leavers": True, "attrition_rate_pct": ":.2f"},
            labels={
                "est_cost_usd": f"Estimated Replacement Cost ({multiplier:.2f}x Annual Salary, USD)",
                "job_role": "",
                "attrition_rate_pct": "Attrition %",
            },
            title=f"Modeled Replacement Cost Exposure by Job Role ({multiplier:.2f}x Benchmark)",
        )
        fig_cost.update_traces(textposition="outside")
        fig_cost.update_xaxes(rangemode="tozero")
        st.plotly_chart(_plotly_layout_defaults(fig_cost, 470), use_container_width=True)

    st.caption(
        "Disclosure: Replacement costs apply SHRM/Gallup benchmark salary multipliers (0.5x–1.5x leaver annual income) "
        "to illustrate modeled financial exposure, not observed accounting ledger costs."
    )


def render_drivers_tab(filtered: pd.DataFrame, baseline_rate: float) -> None:
    """Render Wilson CI driver forest chart and OverTime x JobLevel / Tenure Band heatmaps."""
    driver_cols = {
        "OverTime": "over_time",
        "Business Travel": "business_travel",
        "Marital Status": "marital_status",
        "Stock Option Level": "stock_option_level",
        "Job Level": "job_level",
    }

    rows: list[dict[str, Any]] = []
    for label_prefix, col in driver_cols.items():
        for cat, grp in filtered.groupby(col):
            n = int(len(grp))
            leavers = int(grp["attrition_flag"].sum())
            rate, ci_low, ci_high = wilson_ci(leavers, n)
            rows.append(
                {
                    "segment": f"{label_prefix}: {cat}",
                    "n": n,
                    "leavers": leavers,
                    "rate_pct": rate * 100.0,
                    "ci_low": ci_low * 100.0,
                    "ci_high": ci_high * 100.0,
                    "err_plus": (ci_high - rate) * 100.0,
                    "err_minus": (rate - ci_low) * 100.0,
                    "guardrail": "OK (n>=30)" if n >= 30 else "Low n (<30)",
                }
            )

    driver_df = pd.DataFrame(rows).sort_values("rate_pct", ascending=True)
    bar_colors = [CRIMSON if r >= 25.0 else (AMBER if r >= baseline_rate * 100.0 else NAVY) for r in driver_df["rate_pct"]]

    fig_forest = go.Figure(
        go.Bar(
            x=driver_df["rate_pct"],
            y=driver_df["segment"],
            orientation="h",
            marker_color=bar_colors,
            error_x={
                "type": "data",
                "symmetric": False,
                "array": driver_df["err_plus"],
                "arrayminus": driver_df["err_minus"],
                "color": "#1E293B",
                "thickness": 1.4,
            },
            customdata=np.stack([driver_df["n"], driver_df["leavers"], driver_df["ci_low"], driver_df["ci_high"], driver_df["guardrail"]], axis=-1),
            hovertemplate="<b>%{y}</b><br>Rate: %{x:.2f}% (95% CI: %{customdata[2]:.1f}%–%{customdata[3]:.1f}%)<br>Leavers: %{customdata[1]} / %{customdata[0]} (%{customdata[4]})<extra></extra>",
        )
    )
    fig_forest.add_vline(x=baseline_rate * 100.0, line_dash="dash", line_color=SLATE, annotation_text="Company Baseline")
    fig_forest.update_layout(
        title="Attrition Rate by Key Driver with 95% Wilson Score Confidence Intervals",
        xaxis_title="Attrition Rate (%)",
        yaxis_title="",
        xaxis_rangemode="tozero",
    )
    st.plotly_chart(_plotly_layout_defaults(fig_forest, 540), use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        piv_jl = filtered.pivot_table(index="over_time", columns="job_level", values="attrition_flag", aggfunc="mean") * 100.0
        cnt_jl = filtered.pivot_table(index="over_time", columns="job_level", values="headcount", aggfunc="sum")
        text_jl = [[f"{piv_jl.iloc[i, j]:.1f}%\n(n={int(cnt_jl.iloc[i, j])})" if not pd.isna(piv_jl.iloc[i, j]) else "N/A" for j in range(piv_jl.shape[1])] for i in range(piv_jl.shape[0])]
        fig_hm1 = go.Figure(
            go.Heatmap(
                z=piv_jl.values,
                x=[f"Level {c}" for c in piv_jl.columns],
                y=[f"OverTime: {y}" for y in piv_jl.index],
                text=text_jl,
                texttemplate="%{text}",
                colorscale=[[0.0, "#F8FAFC"], [0.4, AMBER], [1.0, CRIMSON]],
                zmin=0,
                zmax=60,
            )
        )
        fig_hm1.update_layout(title="OverTime x Job Level Attrition Heatmap (%)")
        st.plotly_chart(_plotly_layout_defaults(fig_hm1, 340), use_container_width=True)

    with c2:
        order_tb = [t for t in ["0-1 yrs", "2-4 yrs", "5-9 yrs", "10+ yrs"] if t in filtered["tenure_band"].unique()]
        piv_tb = (filtered.pivot_table(index="over_time", columns="tenure_band", values="attrition_flag", aggfunc="mean") * 100.0).reindex(columns=order_tb)
        cnt_tb = filtered.pivot_table(index="over_time", columns="tenure_band", values="headcount", aggfunc="sum").reindex(columns=order_tb)
        text_tb = [[f"{piv_tb.iloc[i, j]:.1f}%\n(n={int(cnt_tb.iloc[i, j])})" if not pd.isna(piv_tb.iloc[i, j]) else "N/A" for j in range(piv_tb.shape[1])] for i in range(piv_tb.shape[0])]
        fig_hm2 = go.Figure(
            go.Heatmap(
                z=piv_tb.values,
                x=list(piv_tb.columns),
                y=[f"OverTime: {y}" for y in piv_tb.index],
                text=text_tb,
                texttemplate="%{text}",
                colorscale=[[0.0, "#F8FAFC"], [0.4, AMBER], [1.0, CRIMSON]],
                zmin=0,
                zmax=60,
            )
        )
        fig_hm2.update_layout(title="OverTime x Tenure Band Attrition Heatmap (%)")
        st.plotly_chart(_plotly_layout_defaults(fig_hm2, 340), use_container_width=True)


def render_survival_and_causal_tab(stats_data: dict[str, Any]) -> None:
    """Render Kaplan-Meier survival curves, Kitagawa mix-shift, and VIF-clean Logit Odds Ratios."""
    surv = stats_data["survival_analysis"]["by_over_time"]
    lr = surv["logrank_test"]

    col1, col2 = st.columns(2)
    with col1:
        fig_km = go.Figure()
        for grp, color in [("No", NAVY), ("Yes", CRIMSON)]:
            cdf = pd.DataFrame(surv["groups"][grp]["curve"])
            cdf = cdf[cdf["time"] <= 30]
            fig_km.add_trace(
                go.Scatter(
                    x=cdf["time"],
                    y=cdf["survival"] * 100.0,
                    mode="lines",
                    line={"shape": "hv", "color": color, "width": 2.5},
                    name=f"OverTime = {grp} (n={surv['groups'][grp]['n']})",
                )
            )
        fig_km.update_layout(
            title=f"Kaplan-Meier Retention by OverTime (Log-Rank chi2={lr['test_statistic']:.1f}, p={lr['p_value']:.2e})",
            xaxis_title="Years at Company (Snapshot Tenure)",
            yaxis_title="Retention Probability (%)",
            yaxis_range=[0, 105],
        )
        st.plotly_chart(_plotly_layout_defaults(fig_km, 430), use_container_width=True)
        st.caption(stats_data["survival_analysis"]["censoring_note"])

    with col2:
        comps = {c["id"]: c for c in stats_data["kitagawa_confounding"]["comparisons"]}
        dept_k = comps["department_by_job_level"]
        ot_k = comps["over_time_by_job_level"]
        fig_kit = go.Figure(
            data=[
                go.Bar(
                    name="Sales vs. R&D (by JobLevel)",
                    x=["Total Gap", "Pure Rate Effect", "Mix-Shift Effect"],
                    y=[dept_k["total_change"] * 100, dept_k["pure_rate_effect"] * 100, dept_k["mix_shift_effect"] * 100],
                    marker_color=NAVY,
                ),
                go.Bar(
                    name="OverTime Yes vs. No (by JobLevel)",
                    x=["Total Gap", "Pure Rate Effect", "Mix-Shift Effect"],
                    y=[ot_k["total_change"] * 100, ot_k["pure_rate_effect"] * 100, ot_k["mix_shift_effect"] * 100],
                    marker_color=CRIMSON,
                ),
            ]
        )
        fig_kit.add_hline(y=0, line_color="#1E293B", line_width=1)
        fig_kit.update_layout(
            barmode="group",
            title="Kitagawa Mix-Shift Decomposition (Percentage Points)",
            yaxis_title="Attrition Rate Difference (pp)",
        )
        st.plotly_chart(_plotly_layout_defaults(fig_kit, 430), use_container_width=True)

    logit = stats_data["multivariate_modeling"]["statsmodels_logit_hc3"]
    cv = stats_data["multivariate_modeling"]["sklearn_stratified_5fold_cv"]
    coefs = pd.DataFrame(logit["coefficients"]).sort_values("odds_ratio", ascending=True)
    sig_colors = [SLATE if p >= 0.05 else (CRIMSON if or_v > 1 else TEAL) for p, or_v in zip(coefs["p_value"], coefs["odds_ratio"], strict=True)]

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
    fig_or.add_vline(x=1.0, line_dash="dash", line_color="#1E293B")
    fig_or.update_xaxes(type="log", title="Adjusted Odds Ratio (Log Scale, HC3 Robust 95% CI)")
    fig_or.update_layout(
        title=f"VIF-Clean Multivariate Logistic Odds Ratios (5-Fold CV ROC-AUC={cv['roc_auc_mean']:.3f}, McFadden R2={logit['pseudo_r2_mcfadden']:.3f})"
    )
    st.plotly_chart(_plotly_layout_defaults(fig_or, 560), use_container_width=True)


def render_forensics_and_pilot_tab(filtered: pd.DataFrame, stats_data: dict[str, Any]) -> None:
    """Render skewed pay/tenure distributions and A/B retention pilot power table."""
    c1, c2 = st.columns(2)
    with c1:
        fig_inc = px.violin(
            filtered,
            x="attrition",
            y="monthly_income",
            color="attrition",
            box=True,
            points=False,
            color_discrete_map={"No": NAVY, "Yes": CRIMSON},
            labels={"attrition": "Attrition", "monthly_income": "Monthly Income (USD)"},
            title="Monthly Income Distribution (Attrition No vs. Yes)",
        )
        st.plotly_chart(_plotly_layout_defaults(fig_inc, 420), use_container_width=True)

    with c2:
        fig_ten = px.violin(
            filtered,
            x="attrition",
            y="years_at_company",
            color="attrition",
            box=True,
            points=False,
            color_discrete_map={"No": NAVY, "Yes": CRIMSON},
            labels={"attrition": "Attrition", "years_at_company": "Years at Company"},
            title="Tenure Distribution (Attrition No vs. Yes)",
        )
        st.plotly_chart(_plotly_layout_defaults(fig_ten, 420), use_container_width=True)

    pilot = stats_data["retention_pilot_experiment"]
    st.subheader("Retention Pilot Statistical Power & Holdout Design (Alpha=0.05, Power=0.80)")
    st.info(pilot["recommended_design"])
    scen_df = pd.DataFrame(pilot["sample_size_scenarios"])
    st.dataframe(scen_df, use_container_width=True)


def main() -> None:
    """Run the Streamlit executive dashboard."""
    st.set_page_config(
        page_title="IBM HR Attrition & Replacement Cost Analytics",
        page_icon="📊",
        layout="wide",
    )

    df = load_gold_mart()
    stats_data = load_statistical_summary()

    st.title("IBM HR Employee Attrition & Replacement Cost Analytics")
    st.markdown(
        "Executive decision-support workbench built on the Gold Kimball Star Schema (`hr_analytics.duckdb`) "
        "and veteran non-parametric, survival, and causal-confounding analytics."
    )

    with st.sidebar:
        st.header("Executive Filters")
        depts = sorted(df["department"].unique().tolist())
        sel_depts = st.multiselect("Department", depts, default=depts)

        roles = sorted(df["job_role"].unique().tolist())
        sel_roles = st.multiselect("Job Role", roles, default=roles)

        ot_opts = ["Yes", "No"]
        sel_ot = st.multiselect("OverTime", ot_opts, default=ot_opts)

        levels = sorted(df["job_level"].unique().tolist())
        sel_levels = st.multiselect("Job Level", levels, default=levels)

        st.divider()
        st.header("Replacement Cost Simulator")
        multiplier = st.slider(
            "SHRM / Gallup Salary Multiplier",
            min_value=0.50,
            max_value=1.50,
            value=1.00,
            step=0.05,
            help="Modeled benchmark replacement cost as a multiple of leaver annual_income (0.5x Low, 1.0x Mid, 1.5x High).",
        )

    filtered = build_filtered_frame(df, sel_depts, sel_roles, sel_ot, sel_levels)
    if filtered.empty:
        st.warning("No employee records match the selected filters. Adjust sidebar selections.")
        return

    headcount = int(len(filtered))
    leavers = int(filtered["attrition_flag"].sum())
    attr_rate = (leavers / headcount) if headcount > 0 else 0.0
    med_income = float(filtered["monthly_income"].median())
    ot_share = float(filtered["over_time_flag"].mean())
    est_cost_scenario = float(filtered.loc[filtered["attrition_flag"] == 1, "annual_income"].sum() * multiplier)

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Headcount", f"{headcount:,}")
    k2.metric("Leavers", f"{leavers:,}")
    k3.metric("Attrition Rate", f"{attr_rate * 100:.2f}%", delta=f"{(attr_rate - stats_data['metadata']['attrition_rate']) * 100:+.2f} pp vs Co.")
    k4.metric("Median Income / Mo", f"${med_income:,.0f}")
    k5.metric("OverTime Share", f"{ot_share * 100:.1f}%")
    k6.metric(f"Est. Cost ({multiplier:.2f}x)", f"${est_cost_scenario / 1e6:.2f}M")

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "Role Risk & Financial Exposure",
            "Drivers & Interaction Heatmaps",
            "Survival & Causal Confounding",
            "Distribution Forensics & Pilot Power",
        ]
    )

    with tab1:
        render_overview_tab(filtered, multiplier, float(stats_data["metadata"]["attrition_rate"]))
    with tab2:
        render_drivers_tab(filtered, float(stats_data["metadata"]["attrition_rate"]))
    with tab3:
        render_survival_and_causal_tab(stats_data)
    with tab4:
        render_forensics_and_pilot_tab(filtered, stats_data)

    st.divider()
    st.markdown("**Author:** Bùi Nhất Phong | `bnphongdata`  •  *Observational analytics; replacement costs represent SHRM/Gallup benchmark scenarios.*")


if __name__ == "__main__":
    main()
