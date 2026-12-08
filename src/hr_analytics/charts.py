"""Publication-grade 200-DPI executive visualizations for IBM HR Attrition Analytics.

Author: Bùi Nhất Phong (bnphongdata)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

from hr_analytics.stats_helpers import wilson_ci

matplotlib.use("Agg")

# Colorblind-safe Okabe-Ito / Navy-Slate-Amber-Crimson palette
NAVY = "#1B365D"
SLATE = "#4A6572"
AMBER = "#E69F00"
CRIMSON = "#D55E00"
TEAL = "#009E73"
SKY = "#56B4E9"
LIGHT_BG = "#F8FAFC"
GRID_COLOR = "#E2E8F0"
TEXT_DARK = "#1E293B"
TEXT_MUTED = "#475569"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DUCKDB_PATH = PROJECT_ROOT / "data" / "gold" / "hr_analytics.duckdb"
DEFAULT_STATS_JSON_PATH = PROJECT_ROOT / "reports" / "outputs" / "statistical_summary.json"
DEFAULT_FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
AUTHOR_FOOTNOTE = "Source: IBM HR Gold Star Schema (N=1,470, Leavers=237) | Author: Bùi Nhất Phong (bnphongdata)"


def _configure_style() -> None:
    """Apply clean publication-grade matplotlib defaults."""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Segoe UI"],
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.8,
            "axes.facecolor": "white",
            "figure.facecolor": "white",
            "text.color": TEXT_DARK,
            "axes.labelcolor": TEXT_DARK,
            "xtick.color": TEXT_MUTED,
            "ytick.color": TEXT_MUTED,
            "savefig.dpi": 200,
        }
    )


def _despine(ax: plt.Axes) -> None:
    """Remove top and right chart spines for clean visual hierarchy."""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def _add_footer(fig: plt.Figure, extra_note: str = "") -> None:
    """Place consistent attribution and methodology note at bottom of figure."""
    note = f"{AUTHOR_FOOTNOTE}  |  {extra_note}" if extra_note else AUTHOR_FOOTNOTE
    fig.text(
        0.01,
        0.012,
        note,
        fontsize=8.2,
        color=TEXT_MUTED,
        ha="left",
        va="bottom",
    )


def _load_inputs(
    duckdb_path: Path = DEFAULT_DUCKDB_PATH,
    stats_json_path: Path = DEFAULT_STATS_JSON_PATH,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load analytical mart from Gold DuckDB and statistical summary JSON."""
    con = duckdb.connect(str(duckdb_path), read_only=True)
    try:
        df = con.execute("SELECT * FROM vw_employee_attrition_mart").fetchdf()
    finally:
        con.close()
    with stats_json_path.open("r", encoding="utf-8") as f:
        stats_data = json.load(f)
    return df, stats_data


def _plot_01_driver_forest(stats_data: dict[str, Any], out_path: Path) -> None:
    """Chart 1: Attrition rates with 95% Wilson CIs across key categorical drivers."""
    baseline = float(stats_data["metadata"]["attrition_rate"]) * 100.0
    target_features = {
        "over_time": "OverTime",
        "business_travel": "Travel",
        "marital_status": "Marital Status",
        "stock_option_level": "Stock Option",
        "job_level": "Job Level",
    }

    pretty_cat = {
        "Yes": "Yes",
        "No": "No",
        "Travel_Frequently": "Frequent",
        "Travel_Rarely": "Rarely",
        "Non-Travel": "Non-Travel",
        "Single": "Single",
        "Married": "Married",
        "Divorced": "Divorced",
        "0": "Level 0 (None)",
        "1": "Level 1",
        "2": "Level 2",
        "3": "Level 3",
        "4": "Level 4",
        "5": "Level 5",
    }

    rows: list[dict[str, Any]] = []
    for test in stats_data["hypothesis_testing"]["categorical_tests"]:
        feat = test["feature"]
        if feat not in target_features:
            continue
        for sg in test["subgroups"]:
            cat = str(sg["category"])
            rows.append(
                {
                    "driver": target_features[feat],
                    "label": f"{target_features[feat]}: {pretty_cat.get(cat, cat)}",
                    "rate": sg["attrition_rate"] * 100.0,
                    "ci_low": sg["wilson_ci_low"] * 100.0,
                    "ci_high": sg["wilson_ci_high"] * 100.0,
                    "n": int(sg["n"]),
                    "leavers": int(sg["leavers"]),
                    "q_val": float(test["fdr_q_value"]),
                }
            )

    df_plot = pd.DataFrame(rows).sort_values("rate", ascending=True).reset_index(drop=True)

    fig, ax = plt.subplots(figsize=(12.5, 8.2))
    y_pos = np.arange(len(df_plot))

    colors = []
    for r in df_plot["rate"]:
        if r >= 25.0:
            colors.append(CRIMSON)
        elif r >= baseline:
            colors.append(AMBER)
        else:
            colors.append(NAVY)

    # Zero-baseline horizontal bars with subtle fill + crisp Wilson 95% CI intervals
    ax.barh(
        y_pos,
        df_plot["rate"],
        height=0.58,
        color=colors,
        alpha=0.86,
        edgecolor="none",
        zorder=2,
    )
    xerr_low = np.maximum(0.0, df_plot["rate"] - df_plot["ci_low"])
    xerr_high = np.maximum(0.0, df_plot["ci_high"] - df_plot["rate"])
    ax.errorbar(
        df_plot["rate"],
        y_pos,
        xerr=[xerr_low, xerr_high],
        fmt="o",
        color=TEXT_DARK,
        ecolor=TEXT_DARK,
        elinewidth=1.4,
        capsize=3.5,
        markersize=4.2,
        zorder=3,
    )

    ax.axvline(baseline, color=SLATE, linestyle="--", linewidth=1.3, zorder=1)
    ax.text(
        baseline + 0.5,
        len(df_plot) - 0.25,
        f"Company Baseline: {baseline:.2f}%",
        color=SLATE,
        fontsize=9.2,
        fontweight="bold",
        va="bottom",
    )

    for idx, row in df_plot.iterrows():
        txt_x = row["ci_high"] + 0.75
        ax.text(
            txt_x,
            idx,
            f"{row['rate']:.1f}%  [{row['ci_low']:.1f}–{row['ci_high']:.1f}%]  (n={row['n']})",
            va="center",
            ha="left",
            fontsize=8.6,
            color=TEXT_DARK,
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(df_plot["label"], fontsize=9.5)
    ax.set_ylim(-0.7, len(df_plot) + 0.35)
    ax.set_xlim(0, max(df_plot["ci_high"]) + 15.5)
    ax.xaxis.set_major_formatter(mticker.PercentFormatter(decimals=0))
    ax.set_xlabel("Observed Attrition Rate (%) with 95% Wilson Score Confidence Interval", fontsize=10.2, labelpad=8)
    ax.grid(axis="x", color=GRID_COLOR, linestyle="-", linewidth=0.7, zorder=0)
    _despine(ax)

    # Legend for risk bands
    from matplotlib.patches import Patch

    legend_handles = [
        Patch(facecolor=CRIMSON, alpha=0.86, label="High Risk (>= 25.0%)"),
        Patch(facecolor=AMBER, alpha=0.86, label="Above Baseline (16.12% - 24.9%)"),
        Patch(facecolor=NAVY, alpha=0.86, label="Below Baseline (< 16.12%)"),
    ]
    ax.legend(
        handles=legend_handles,
        loc="lower right",
        frameon=True,
        facecolor="white",
        edgecolor=GRID_COLOR,
        fontsize=9.0,
    )

    fig.suptitle(
        "Overtime, Entry-Level Roles, Frequent Travel & Zero Equity Double to Triple Attrition Risk",
        fontsize=13.6,
        fontweight="bold",
        x=0.02,
        ha="left",
        y=0.975,
    )
    ax.set_title(
        "Attrition rates across 5 BH-FDR significant drivers (all q < 1e-10) | Zero-baseline | All segments meet n >= 30 guardrail",
        fontsize=10.0,
        color=TEXT_MUTED,
        loc="left",
        pad=12,
    )

    _add_footer(fig, "Error bars show 95% Wilson Score CIs; observational association only")
    fig.tight_layout(rect=[0.01, 0.04, 0.99, 0.935])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def _plot_02_role_risk_vs_cost(df: pd.DataFrame, stats_data: dict[str, Any], out_path: Path) -> None:
    """Chart 2: 2-panel Job Role Attrition Rate vs Median Income & Replacement Cost Exposure."""
    baseline = float(stats_data["metadata"]["attrition_rate"]) * 100.0
    overall_med_income = float(df["monthly_income"].median())

    grp = (
        df.groupby("job_role", as_index=False)
        .agg(
            n=("headcount", "sum"),
            leavers=("attrition_flag", "sum"),
            median_income=("monthly_income", "median"),
            cost_mid_usd=("est_replacement_cost_mid_usd", "sum"),
        )
        .reset_index(drop=True)
    )
    grp["rate_pct"] = (grp["leavers"] / grp["n"]) * 100.0
    grp["cost_mid_m"] = grp["cost_mid_usd"] / 1e6
    ci_bounds = [wilson_ci(int(r.leavers), int(r.n)) for r in grp.itertuples()]
    grp["ci_low"] = [c[1] * 100.0 for c in ci_bounds]
    grp["ci_high"] = [c[2] * 100.0 for c in ci_bounds]

    short_role = {
        "Sales Representative": "Sales Rep",
        "Laboratory Technician": "Lab Technician",
        "Human Resources": "Human Resources",
        "Sales Executive": "Sales Executive",
        "Research Scientist": "Research Scientist",
        "Manufacturing Director": "Mfg. Director",
        "Healthcare Representative": "Healthcare Rep",
        "Manager": "Manager",
        "Research Director": "Research Director",
    }
    grp["short_label"] = grp["job_role"].map(lambda x: short_role.get(x, x))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.4, 7.0), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Panel A: Quadrant Scatter (Median Monthly Income vs Attrition Rate, bubble = Mid Cost Exposure)
    colors_scatter = [
        CRIMSON if r >= 23.0 else (AMBER if r >= baseline else NAVY)
        for r in grp["rate_pct"]
    ]
    sizes = 120 + (grp["cost_mid_m"] / grp["cost_mid_m"].max()) * 1150
    ax1.scatter(
        grp["median_income"],
        grp["rate_pct"],
        s=sizes,
        c=colors_scatter,
        alpha=0.82,
        edgecolors=TEXT_DARK,
        linewidth=1.1,
        zorder=3,
    )
    ax1.axhline(baseline, color=SLATE, linestyle="--", linewidth=1.2, zorder=1)
    ax1.axvline(overall_med_income, color=SLATE, linestyle=":", linewidth=1.2, zorder=1)
    ax1.text(18800, baseline + 0.7, f"Baseline: {baseline:.1f}%", fontsize=8.5, color=SLATE, ha="right")
    ax1.text(
        overall_med_income + 300,
        34.5,
        f"Overall Median\n${overall_med_income:,.0f}/mo",
        fontsize=8.3,
        color=SLATE,
        ha="left",
        va="top",
        parse_math=False,
    )

    # Custom non-overlapping label offsets (dx, dy in points) tuned for the 9 roles
    label_offsets = {
        "Sales Representative": (14, 0),
        "Laboratory Technician": (18, 22),
        "Human Resources": (20, -4),
        "Research Scientist": (16, -24),
        "Sales Executive": (20, 6),
        "Manufacturing Director": (16, 18),
        "Healthcare Representative": (16, -20),
        "Manager": (-14, 15),
        "Research Director": (-14, -15),
    }
    for row in grp.itertuples():
        dx, dy = label_offsets.get(row.job_role, (10, 6))
        ha = "right" if dx < 0 else "left"
        ax1.annotate(
            f"{row.short_label}\n({row.rate_pct:.1f}%, ${row.cost_mid_m:.2f}M)",
            xy=(row.median_income, row.rate_pct),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=8.2,
            ha=ha,
            va="center",
            color=TEXT_DARK,
            arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.8},
            zorder=4,
            parse_math=False,
        )

    ax1.set_xlim(1200, 19500)
    ax1.set_ylim(0, 44.5)
    ax1.xaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    ax1.yaxis.set_major_formatter(mticker.PercentFormatter(decimals=0))
    ax1.set_xlabel("Median Monthly Income (USD)", fontsize=10.0, labelpad=8)
    ax1.set_ylabel("Attrition Rate (%)", fontsize=10.0, labelpad=8)
    ax1.set_title("A. Risk vs. Pay Quadrant (Bubble = 1.0x Benchmark Exposure)", fontsize=10.8, fontweight="bold", loc="left", pad=10)
    ax1.grid(True, color=GRID_COLOR, linewidth=0.7, zorder=0)
    _despine(ax1)

    # Panel B: Zero-Baseline Horizontal Bar of Est. Replacement Cost Mid (1.0x Annual Income, $M)
    grp_cost = grp.sort_values("cost_mid_m", ascending=True).reset_index(drop=True)
    y2 = np.arange(len(grp_cost))
    bar_colors = [
        CRIMSON if r >= 2.0 else (AMBER if r >= 1.0 else NAVY)
        for r in grp_cost["cost_mid_m"]
    ]
    ax2.barh(y2, grp_cost["cost_mid_m"], height=0.60, color=bar_colors, alpha=0.88, zorder=2)
    for idx, row in grp_cost.iterrows():
        ax2.text(
            row["cost_mid_m"] + 0.09,
            idx,
            f"${row['cost_mid_m']:.2f}M  ({int(row['leavers'])}/{int(row['n'])} = {row['rate_pct']:.1f}%)",
            va="center",
            ha="left",
            fontsize=8.6,
            color=TEXT_DARK,
        )

    ax2.set_yticks(y2)
    ax2.set_yticklabels(grp_cost["short_label"], fontsize=9.4)
    ax2.set_xlim(0, grp_cost["cost_mid_m"].max() + 2.35)
    ax2.xaxis.set_major_formatter(mticker.StrMethodFormatter("${x:.1f}M"))
    ax2.set_xlabel("Est. Benchmark Replacement Cost Exposure (1.0x Annual Salary, USD Millions)", fontsize=10.0, labelpad=8)
    ax2.set_title("B. Modeled Financial Exposure by Role (Total Mid = $13.61M)", fontsize=10.8, fontweight="bold", loc="left", pad=10)
    ax2.grid(axis="x", color=GRID_COLOR, linewidth=0.7, zorder=0)
    _despine(ax2)

    fig.suptitle(
        "Sales Reps Lead Attrition Rate (39.8%), While Sales Executives Drive #1 Replacement Cost Exposure ($5.12M)",
        fontsize=13.3,
        fontweight="bold",
        x=0.02,
        ha="left",
        y=0.97,
    )
    _add_footer(fig, "Benchmark scenario = 1.0x leaver annual_income (SHRM/Gallup mid benchmark, not observed accounting ledger cost)")
    fig.tight_layout(rect=[0.01, 0.04, 0.99, 0.93])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def _plot_03_distribution_forensics(df: pd.DataFrame, stats_data: dict[str, Any], out_path: Path) -> None:
    """Chart 3: Skewed MonthlyIncome & YearsAtCompany distributions (Attrition Yes vs No)."""
    import seaborn as sns

    forensics = stats_data["distribution_forensics"]
    cont_map = {t["feature"]: t for t in stats_data["hypothesis_testing"]["continuous_tests"]}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.2, 6.6))

    panels = [
        (
            ax1,
            "monthly_income",
            "Monthly Income (USD)",
            "A. Monthly Income Skew & Pay Gap (Leavers Earn $2,002 Less at Median)",
            mticker.StrMethodFormatter("${x:,.0f}"),
            21000,
        ),
        (
            ax2,
            "years_at_company",
            "Years at Company",
            "B. Company Tenure Concentration (50% of Leavers Exit by Year 3 vs. Year 6)",
            mticker.StrMethodFormatter("{x:.0f}y"),
            36,
        ),
    ]

    yes_df = df[df["attrition_flag"] == 1]
    no_df = df[df["attrition_flag"] == 0]

    for ax, col, xlabel, title, fmt, xmax in panels:
        sns.kdeplot(
            data=no_df,
            x=col,
            ax=ax,
            color=NAVY,
            fill=True,
            alpha=0.22,
            linewidth=2.0,
            clip=(0, xmax),
            label="Active / Retained (n=1,233)",
        )
        sns.kdeplot(
            data=yes_df,
            x=col,
            ax=ax,
            color=CRIMSON,
            fill=True,
            alpha=0.28,
            linewidth=2.2,
            clip=(0, xmax),
            label="Attrition = Yes (n=237)",
        )

        f_yes = forensics[col]["attrition_yes"]
        f_no = forensics[col]["attrition_no"]
        test = cont_map[col]

        med_yes, med_no = f_yes["median"], f_no["median"]
        win_yes, win_no = f_yes["winsorized_mean_5pct"], f_no["winsorized_mean_5pct"]

        ax.axvline(med_yes, color=CRIMSON, linestyle="--", linewidth=1.6)
        ax.axvline(med_no, color=NAVY, linestyle="--", linewidth=1.6)
        ax.axvline(win_yes, color=AMBER, linestyle=":", linewidth=1.4)
        ax.axvline(win_no, color=TEAL, linestyle=":", linewidth=1.4)

        ymax = ax.get_ylim()[1]
        ax.set_ylim(0, ymax * 1.15)
        ymax_new = ymax * 1.15

        if col == "monthly_income":
            stat_box = (
                f"Leavers:   Median=${med_yes:,.0f} (IQR ${f_yes['iqr']:,.0f})\n"
                f"           5% Winsorized Mean=${win_yes:,.0f}\n"
                f"Active:    Median=${med_no:,.0f} (IQR ${f_no['iqr']:,.0f})\n"
                f"           5% Winsorized Mean=${win_no:,.0f}\n"
                f"Mann-Whitney p={test['p_value']:.2e} (FDR q={test['fdr_q_value']:.2e})\n"
                f"Cliff's Delta = {test['cliffs_delta']:.3f} ({test['effect_magnitude']})"
            )
            ax.text(
                med_yes,
                ymax_new * 0.96,
                f"Leaver Med: ${med_yes:,.0f}",
                color=CRIMSON,
                fontsize=8.3,
                fontweight="bold",
                ha="center",
                va="top",
                parse_math=False,
                bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "none", "pad": 1.2},
            )
            ax.text(
                med_no + 350,
                ymax_new * 0.72,
                f"Active Med\n${med_no:,.0f}",
                color=NAVY,
                fontsize=8.3,
                fontweight="bold",
                ha="left",
                va="top",
                parse_math=False,
                bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "none", "pad": 1.2},
            )
        else:
            stat_box = (
                f"Leavers:   Median={med_yes:.1f}y (IQR {f_yes['iqr']:.1f}y)\n"
                f"           5% Winsorized Mean={win_yes:.2f}y\n"
                f"Active:    Median={med_no:.1f}y (IQR {f_no['iqr']:.1f}y)\n"
                f"           5% Winsorized Mean={win_no:.2f}y\n"
                f"Mann-Whitney p={test['p_value']:.2e} (FDR q={test['fdr_q_value']:.2e})\n"
                f"Cliff's Delta = {test['cliffs_delta']:.3f} ({test['effect_magnitude']})"
            )
            ax.text(
                med_yes,
                ymax_new * 0.96,
                f"Leaver Med: {med_yes:.1f}y",
                color=CRIMSON,
                fontsize=8.3,
                fontweight="bold",
                ha="center",
                va="top",
                bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "none", "pad": 1.2},
            )
            ax.text(
                med_no + 0.6,
                ymax_new * 0.72,
                f"Active Med\n{med_no:.1f}y",
                color=NAVY,
                fontsize=8.3,
                fontweight="bold",
                ha="left",
                va="top",
                bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "none", "pad": 1.2},
            )

        ax.text(
            0.97,
            0.66,
            stat_box,
            transform=ax.transAxes,
            ha="right",
            va="top",
            fontsize=8.3,
            family="monospace",
            parse_math=False,
            bbox={"boxstyle": "round,pad=0.45", "facecolor": LIGHT_BG, "edgecolor": "#CBD5E1", "alpha": 0.95},
        )

        ax.set_xlim(0, xmax)
        ax.set_ylim(bottom=0)
        ax.xaxis.set_major_formatter(fmt)
        ax.set_xlabel(xlabel, fontsize=10.0, labelpad=8)
        ax.set_ylabel("Kernel Density", fontsize=10.0, labelpad=8)
        ax.set_title(title, fontsize=10.8, fontweight="bold", loc="left", pad=10)
        ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor=GRID_COLOR, fontsize=8.8)
        ax.grid(axis="x", color=GRID_COLOR, linewidth=0.7, zorder=0)
        _despine(ax)

    fig.suptitle(
        "Leavers Skew Significantly Lower on Pay (Cliff's Delta = -0.311) and Tenure (Cliff's Delta = -0.298)",
        fontsize=13.5,
        fontweight="bold",
        x=0.02,
        ha="left",
        y=0.975,
    )
    _add_footer(fig, "Dashed lines = group medians; dotted lines = 5% Winsorized means; non-parametric tests used for right-skew")
    fig.tight_layout(rect=[0.01, 0.04, 0.99, 0.935])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def _plot_04_km_survival(stats_data: dict[str, Any], out_path: Path) -> None:
    """Chart 4: Kaplan-Meier tenure survival curves by OverTime Yes vs No with 95% CI & At-Risk table."""
    surv = stats_data["survival_analysis"]["by_over_time"]
    lr = surv["logrank_test"]
    groups = surv["groups"]

    fig = plt.figure(figsize=(12.8, 7.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[4.3, 1.05], hspace=0.22)
    ax = fig.add_subplot(gs[0])
    ax_tbl = fig.add_subplot(gs[1], sharex=ax)

    styles = {
        "No": {"color": NAVY, "label": f"OverTime = No (n={groups['No']['n']}, events={groups['No']['events']})"},
        "Yes": {"color": CRIMSON, "label": f"OverTime = Yes (n={groups['Yes']['n']}, events={groups['Yes']['events']})"},
    }

    for grp_name in ["No", "Yes"]:
        g = groups[grp_name]
        curve = pd.DataFrame(g["curve"])
        curve = curve[curve["time"] <= 30].copy()
        st = styles[grp_name]
        ax.step(
            curve["time"],
            curve["survival"] * 100.0,
            where="post",
            color=st["color"],
            linewidth=2.3,
            label=st["label"],
            zorder=3,
        )
        ax.fill_between(
            curve["time"],
            curve["ci_low"] * 100.0,
            curve["ci_high"] * 100.0,
            step="post",
            color=st["color"],
            alpha=0.16,
            zorder=2,
        )

    # Annotate 5-yr and 10-yr retention checkpoints
    r5_no = groups["No"]["retention_at_years"]["5"] * 100.0
    r5_yes = groups["Yes"]["retention_at_years"]["5"] * 100.0
    r10_no = groups["No"]["retention_at_years"]["10"] * 100.0
    r10_yes = groups["Yes"]["retention_at_years"]["10"] * 100.0

    ax.axvline(5, color=SLATE, linestyle=":", linewidth=1.1, zorder=1)
    ax.axvline(10, color=SLATE, linestyle=":", linewidth=1.1, zorder=1)
    ax.scatter([5, 5, 10, 10], [r5_no, r5_yes, r10_no, r10_yes], color=[NAVY, CRIMSON, NAVY, CRIMSON], s=38, zorder=4)

    ax.annotate(f"5y: {r5_no:.1f}%", xy=(5, r5_no), xytext=(5.3, r5_no + 3.5), fontsize=8.8, fontweight="bold", color=NAVY)
    ax.annotate(f"5y: {r5_yes:.1f}%", xy=(5, r5_yes), xytext=(4.8, r5_yes - 9.0), fontsize=8.8, fontweight="bold", color=CRIMSON, ha="right")
    ax.annotate(f"10y: {r10_no:.1f}%", xy=(10, r10_no), xytext=(10.3, r10_no + 3.5), fontsize=8.8, fontweight="bold", color=NAVY)
    ax.annotate(f"10y: {r10_yes:.1f}%", xy=(10, r10_yes), xytext=(9.8, r10_yes - 9.0), fontsize=8.8, fontweight="bold", color=CRIMSON, ha="right")

    ax.text(
        0.98,
        0.16,
        f"Log-Rank Test:\nchi2 = {lr['test_statistic']:.2f}, p = {lr['p_value']:.2e}\n5-Yr Gap = {r5_no - r5_yes:.1f} pp",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=9.2,
        bbox={"boxstyle": "round,pad=0.45", "facecolor": LIGHT_BG, "edgecolor": "#CBD5E1"},
    )

    ax.set_xlim(0, 30)
    ax.set_ylim(0, 104)
    ax.yaxis.set_major_formatter(mticker.PercentFormatter(decimals=0))
    ax.set_ylabel("Estimated Retention Probability (%)", fontsize=10.2, labelpad=8)
    ax.grid(True, color=GRID_COLOR, linewidth=0.7, zorder=0)
    ax.legend(loc="lower left", frameon=True, facecolor="white", edgecolor=GRID_COLOR, fontsize=9.2)
    _despine(ax)

    # At-risk table aligned with x-ticks
    ticks = [0, 5, 10, 15, 20, 25, 30]
    ax.set_xticks(ticks)
    ax_tbl.set_xlim(0, 30)
    ax_tbl.set_ylim(0, 2.2)
    ax_tbl.axis("off")
    ax_tbl.text(-0.6, 1.55, "At Risk (OverTime=No)", fontsize=8.8, fontweight="bold", color=NAVY, ha="right", va="center")
    ax_tbl.text(-0.6, 0.55, "At Risk (OverTime=Yes)", fontsize=8.8, fontweight="bold", color=CRIMSON, ha="right", va="center")

    for grp_name, y_row, col in [("No", 1.55, NAVY), ("Yes", 0.55, CRIMSON)]:
        curve_df = pd.DataFrame(groups[grp_name]["curve"])
        for t in ticks:
            sub = curve_df[curve_df["time"] <= t]
            at_risk = int(sub.iloc[-1]["at_risk"]) if not sub.empty else 0
            ax_tbl.text(t, y_row, f"{at_risk}", fontsize=8.8, color=col, ha="center", va="center", fontweight="bold")
    ax_tbl.text(15, -0.25, "Years at Company (Snapshot Tenure)", fontsize=10.0, color=TEXT_DARK, ha="center", va="top")

    fig.suptitle(
        "Overtime Employees Exit Significantly Faster: 5-Year Survival Drops to 75.9% vs. 92.0%",
        fontsize=13.4,
        fontweight="bold",
        x=0.02,
        ha="left",
        y=0.975,
    )
    ax.set_title(
        "Kaplan-Meier tenure retention curves with 95% Greenwood confidence bands (cross-sectional snapshot censoring)",
        fontsize=9.8,
        color=TEXT_MUTED,
        loc="left",
        pad=10,
    )

    _add_footer(fig, "Cross-sectional snapshot survival on years_at_company (active staff right-censored)")
    fig.subplots_adjust(left=0.16, right=0.97, top=0.885, bottom=0.11)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def _plot_05_kitagawa_and_logit(stats_data: dict[str, Any], out_path: Path) -> None:
    """Chart 5: 2-panel Kitagawa Mix-Shift decomposition + VIF-clean Multivariate Logistic Odds Ratios."""
    comps = {c["id"]: c for c in stats_data["kitagawa_confounding"]["comparisons"]}
    dept_k = comps["department_by_job_level"]
    ot_k = comps["over_time_by_job_level"]

    logit = stats_data["multivariate_modeling"]["statsmodels_logit_hc3"]
    cv = stats_data["multivariate_modeling"]["sklearn_stratified_5fold_cv"]
    vif = stats_data["multivariate_modeling"]["vif_analysis"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.8, 7.2), gridspec_kw={"width_ratios": [1.0, 1.25]})

    # Panel A: Kitagawa Decomposition grouped bars (Total Gap, Pure Rate Effect, Mix-Shift Effect)
    categories = ["Total Observed\nGap", "Pure Rate\nEffect", "Job-Level\nMix-Shift"]
    x = np.arange(len(categories))
    width = 0.34

    sales_vals = [
        dept_k["total_change"] * 100.0,
        dept_k["pure_rate_effect"] * 100.0,
        dept_k["mix_shift_effect"] * 100.0,
    ]
    ot_vals = [
        ot_k["total_change"] * 100.0,
        ot_k["pure_rate_effect"] * 100.0,
        ot_k["mix_shift_effect"] * 100.0,
    ]

    bars1 = ax1.bar(x - width / 2, sales_vals, width, color=NAVY, alpha=0.9, label="Sales vs. R&D (by JobLevel)", zorder=3)
    bars2 = ax1.bar(x + width / 2, ot_vals, width, color=CRIMSON, alpha=0.88, label="OverTime Yes vs. No (by JobLevel)", zorder=3)
    ax1.axhline(0, color=TEXT_DARK, linewidth=1.0, zorder=2)

    for bars in (bars1, bars2):
        for b in bars:
            h = b.get_height()
            va = "bottom" if h >= 0 else "top"
            offset = 0.45 if h >= 0 else -0.55
            ax1.text(
                b.get_x() + b.get_width() / 2.0,
                h + offset,
                f"{h:+.2f} pp",
                ha="center",
                va=va,
                fontsize=8.6,
                fontweight="bold",
                color=TEXT_DARK,
            )

    ax1.annotate(
        "Confounding Suppression:\nR&D has 45% Level-1 staff vs. 17% in Sales,\nmasking nearly half of Sales' +12.84 pp\nwithin-level gap (-6.05 pp mix-shift).",
        xy=(2 - width / 2 - 0.17, -3.2),
        xytext=(-0.38, -13.2),
        fontsize=8.3,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": LIGHT_BG, "edgecolor": "#CBD5E1"},
        arrowprops={"arrowstyle": "->", "color": SLATE, "lw": 1.1, "connectionstyle": "arc3,rad=0.12"},
    )

    ax1.set_xticks(x)
    ax1.set_xticklabels(categories, fontsize=9.4)
    ax1.set_ylim(-14.5, 27.0)
    ax1.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:+.0f} pp"))
    ax1.set_ylabel("Attrition Rate Difference (Percentage Points)", fontsize=10.0, labelpad=8)
    ax1.set_title("A. Kitagawa Mix-Shift Decomposition (Stratified by JobLevel)", fontsize=10.8, fontweight="bold", loc="left", pad=10)
    ax1.legend(loc="upper left", frameon=True, facecolor="white", edgecolor=GRID_COLOR, fontsize=8.6)
    ax1.grid(axis="y", color=GRID_COLOR, linewidth=0.7, zorder=0)
    _despine(ax1)

    # Panel B: Multivariate Logistic Regression Odds Ratios (Top predictors)
    pretty_feat = {
        "over_time_flag": "OverTime = Yes",
        "is_travel_frequently": "Travel: Frequently",
        "is_single": "Marital Status: Single",
        "is_sales_dept": "Department: Sales",
        "years_since_last_promotion": "Yrs Since Promotion (+1 SD)",
        "num_companies_worked": "Prior Employers (+1 SD)",
        "is_male": "Gender: Male",
        "distance_from_home": "Commute Distance (+1 SD)",
        "monthly_income": "Monthly Income (+1 SD)",
        "total_working_years": "Total Working Yrs (+1 SD)",
        "years_with_curr_manager": "Yrs w/ Manager (+1 SD)",
        "work_life_balance": "Work-Life Balance (+1 SD)",
        "environment_satisfaction": "Env. Satisfaction (+1 SD)",
        "job_satisfaction": "Job Satisfaction (+1 SD)",
        "stock_option_level": "Stock Option Level (+1 SD)",
        "job_involvement": "Job Involvement (+1 SD)",
    }

    coefs = pd.DataFrame(logit["coefficients"])
    coefs = coefs[coefs["feature"].isin(pretty_feat)].copy()
    coefs = coefs.sort_values("odds_ratio", ascending=True).reset_index(drop=True)
    coefs["label"] = coefs["feature"].map(pretty_feat)

    y2 = np.arange(len(coefs))
    or_colors = []
    for row in coefs.itertuples():
        if row.p_value >= 0.05:
            or_colors.append(SLATE)
        elif row.odds_ratio > 1.0:
            or_colors.append(CRIMSON)
        else:
            or_colors.append(TEAL)

    ax2.axvline(1.0, color=TEXT_DARK, linestyle="--", linewidth=1.2, zorder=1)
    for idx, row in coefs.iterrows():
        c = or_colors[idx]
        ax2.plot([row["or_ci_low"], row["or_ci_high"]], [idx, idx], color=c, linewidth=2.0, zorder=2)
        ax2.scatter(row["odds_ratio"], idx, color=c, s=55, zorder=3)
        sig_star = "*" if row["p_value"] < 0.05 else "ns"
        text_x = max(row["or_ci_high"] * 1.08, 1.06 if row["or_ci_high"] >= 0.95 else row["or_ci_high"] * 1.08)
        ax2.text(
            text_x,
            idx,
            f"OR={row['odds_ratio']:.2f} [{row['or_ci_low']:.2f}, {row['or_ci_high']:.2f}] ({sig_star})",
            va="center",
            ha="left",
            fontsize=8.0,
            color=TEXT_DARK if row["p_value"] < 0.05 else TEXT_MUTED,
            bbox={"facecolor": "white", "alpha": 0.75, "edgecolor": "none", "pad": 0.8},
        )

    ax2.set_xscale("log")
    ax2.set_xlim(0.38, 28.0)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(coefs["label"], fontsize=8.9)
    ax2.xaxis.set_major_formatter(mticker.ScalarFormatter())
    ax2.set_xticks([0.5, 1.0, 2.0, 4.0, 8.0])
    ax2.set_xlabel("Adjusted Odds Ratio (Log Scale, HC3 Robust 95% CI)", fontsize=10.0, labelpad=8)
    ax2.set_title(
        f"B. VIF-Clean Logit Model (Max VIF={vif['max_final_vif']:.2f}, 5-Fold CV AUC={cv['roc_auc_mean']:.3f})",
        fontsize=10.8,
        fontweight="bold",
        loc="left",
        pad=10,
    )
    ax2.grid(axis="x", color=GRID_COLOR, linewidth=0.7, zorder=0)
    _despine(ax2)

    from matplotlib.lines import Line2D

    leg2 = [
        Line2D([0], [0], marker="o", color=CRIMSON, lw=2, label="Higher Odds (p < 0.05)"),
        Line2D([0], [0], marker="o", color=TEAL, lw=2, label="Protective / Lower Odds (p < 0.05)"),
        Line2D([0], [0], marker="o", color=SLATE, lw=2, label="Non-Significant (p >= 0.05)"),
    ]
    ax2.legend(handles=leg2, loc="lower right", frameon=True, facecolor="white", edgecolor=GRID_COLOR, fontsize=8.2)

    fig.suptitle(
        "Overtime (OR=6.17) & Sales Role Remain Robust Predictors After Controlling for Job-Level Mix & Collinearity",
        fontsize=13.2,
        fontweight="bold",
        x=0.02,
        ha="left",
        y=0.975,
    )
    _add_footer(fig, f"Logit McFadden R2={logit['pseudo_r2_mcfadden']:.3f}; Pruned JobLevel (VIF=11.65) -> 22 features; observational associations")
    fig.tight_layout(rect=[0.01, 0.04, 0.99, 0.935])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def _plot_06_interaction_heatmap(stats_data: dict[str, Any], out_path: Path) -> None:
    """Chart 6: 2-panel Attrition Rate heatmap across OverTime x JobLevel and OverTime x TenureBand."""
    from matplotlib.colors import LinearSegmentedColormap

    ot_jl = pd.DataFrame(stats_data["interaction_breakdowns"]["over_time_x_job_level"])
    ot_tb = pd.DataFrame(stats_data["interaction_breakdowns"]["over_time_x_tenure_band"])

    cmap = LinearSegmentedColormap.from_list("risk_cmap", ["#F8FAFC", "#FDE68A", "#E69F00", "#D55E00", "#991B1B"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.0, 5.8), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Panel A: OverTime x JobLevel (L1..L5)
    jl_order = ["1", "2", "3", "4", "5"]
    jl_labels = ["L1\n(Entry)", "L2\n(Mid)", "L3\n(Senior)", "L4\n(Lead)", "L5\n(Exec)"]
    ot_order = ["Yes", "No"]

    piv1_rate = ot_jl.pivot(index="over_time", columns="job_level", values="attrition_rate").reindex(index=ot_order, columns=jl_order) * 100.0
    piv1_n = ot_jl.pivot(index="over_time", columns="job_level", values="n").reindex(index=ot_order, columns=jl_order)

    im1 = ax1.imshow(piv1_rate.values, cmap=cmap, vmin=0, vmax=60, aspect="auto")
    ax1.set_xticks(np.arange(len(jl_order)))
    ax1.set_xticklabels(jl_labels, fontsize=9.4)
    ax1.set_yticks(np.arange(len(ot_order)))
    ax1.set_yticklabels(["OverTime = Yes", "OverTime = No"], fontsize=9.8, fontweight="bold")

    for i in range(len(ot_order)):
        for j in range(len(jl_order)):
            val = piv1_rate.values[i, j]
            n_val = int(piv1_n.values[i, j])
            txt_color = "white" if val >= 34 else TEXT_DARK
            flag = "\n[low n]" if n_val < 30 else ""
            ax1.text(
                j,
                i,
                f"{val:.1f}%\n(n={n_val}){flag}",
                ha="center",
                va="center",
                fontsize=9.2,
                fontweight="bold" if val >= 25 else "normal",
                color=txt_color,
            )

    # Highlight L1 + OverTime=Yes hotspot
    from matplotlib.patches import Rectangle

    ax1.add_patch(Rectangle((-0.48, -0.48), 0.96, 0.96, fill=False, edgecolor="#111827", linewidth=2.6))
    ax1.set_title("A. OverTime x Job Level (L1 + OT = 52.6%)", fontsize=10.6, fontweight="bold", loc="left", pad=10)

    # Panel B: OverTime x Tenure Band
    tb_order = ["0-1 yrs", "2-4 yrs", "5-9 yrs", "10+ yrs"]
    piv2_rate = ot_tb.pivot(index="over_time", columns="tenure_band", values="attrition_rate").reindex(index=ot_order, columns=tb_order) * 100.0
    piv2_n = ot_tb.pivot(index="over_time", columns="tenure_band", values="n").reindex(index=ot_order, columns=tb_order)

    ax2.imshow(piv2_rate.values, cmap=cmap, vmin=0, vmax=60, aspect="auto")
    ax2.set_xticks(np.arange(len(tb_order)))
    ax2.set_xticklabels(tb_order, fontsize=9.4)
    ax2.set_yticks(np.arange(len(ot_order)))
    ax2.set_yticklabels(["OverTime = Yes", "OverTime = No"], fontsize=9.8, fontweight="bold")

    for i in range(len(ot_order)):
        for j in range(len(tb_order)):
            val = piv2_rate.values[i, j]
            n_val = int(piv2_n.values[i, j])
            txt_color = "white" if val >= 34 else TEXT_DARK
            ax2.text(
                j,
                i,
                f"{val:.1f}%\n(n={n_val})",
                ha="center",
                va="center",
                fontsize=9.2,
                fontweight="bold" if val >= 25 else "normal",
                color=txt_color,
            )

    ax2.add_patch(Rectangle((-0.48, -0.48), 0.96, 0.96, fill=False, edgecolor="#111827", linewidth=2.6))
    ax2.set_title("B. OverTime x Tenure Band (0–1y + OT = 55.1%)", fontsize=10.6, fontweight="bold", loc="left", pad=10)

    for ax in (ax1, ax2):
        ax.set_xticks(np.arange(-0.5, ax.get_xlim()[1], 1), minor=True)
        ax.set_yticks(np.arange(-0.5, 2, 1), minor=True)
        ax.grid(which="minor", color="white", linestyle="-", linewidth=2.0)
        ax.tick_params(which="minor", bottom=False, left=False)

    cbar = fig.colorbar(im1, ax=[ax1, ax2], fraction=0.022, pad=0.025)
    cbar.set_label("Attrition Rate (%)", fontsize=9.5)
    cbar.ax.yaxis.set_major_formatter(mticker.PercentFormatter(decimals=0))

    fig.suptitle(
        "Attrition Exceeds 50% When Overtime Compounds With Entry-Level (52.6%) or Early-Tenure <2y (55.1%)",
        fontsize=13.3,
        fontweight="bold",
        x=0.02,
        ha="left",
        y=0.975,
    )
    _add_footer(fig, "Black borders mark priority intervention cells (n >= 69); L5 + OverTime (n=18) flagged as low-sample")
    fig.subplots_adjust(left=0.10, right=0.88, top=0.83, bottom=0.17, wspace=0.28)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def generate_all_charts(
    duckdb_path: Path | str = DEFAULT_DUCKDB_PATH,
    stats_json_path: Path | str = DEFAULT_STATS_JSON_PATH,
    figures_dir: Path | str = DEFAULT_FIGURES_DIR,
) -> list[Path]:
    """Generate all 6 publication-grade 200-DPI PNG figures into reports/figures/."""
    _configure_style()
    db_path = Path(duckdb_path)
    json_path = Path(stats_json_path)
    out_dir = Path(figures_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    df, stats_data = _load_inputs(db_path, json_path)

    outputs = [
        out_dir / "01_attrition_driver_forest_wilson_ci.png",
        out_dir / "02_job_role_risk_vs_replacement_cost.png",
        out_dir / "03_income_tenure_distribution_forensics.png",
        out_dir / "04_kaplan_meier_tenure_survival.png",
        out_dir / "05_kitagawa_mix_shift_and_multivariate_odds.png",
        out_dir / "06_interaction_heatmap_overtime_role_tenure.png",
    ]

    _plot_01_driver_forest(stats_data, outputs[0])
    _plot_02_role_risk_vs_cost(df, stats_data, outputs[1])
    _plot_03_distribution_forensics(df, stats_data, outputs[2])
    _plot_04_km_survival(stats_data, outputs[3])
    _plot_05_kitagawa_and_logit(stats_data, outputs[4])
    _plot_06_interaction_heatmap(stats_data, outputs[5])

    return outputs


def main() -> None:
    """CLI entry point to render all charts."""
    paths = generate_all_charts()
    for p in paths:
        print(f"Generated: {p} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
