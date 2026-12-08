"""End-to-end orchestrator for IBM HR Attrition Analytics.

Executes Medallion Pipeline -> Statistical Analysis -> 200-DPI Charts -> Bilingual DOCX Reports.
Author: Bùi Nhất Phong (bnphongdata)
"""

from __future__ import annotations

import logging
import time
from typing import Any

from hr_analytics.charts import generate_all_charts
from hr_analytics.pipeline import run_pipeline
from hr_analytics.report_docx import generate_executive_reports
from hr_analytics.statistical_analysis import run_statistical_analysis

logger = logging.getLogger(__name__)


def run_all() -> dict[str, Any]:
    """Execute the full analytics, visualization, and executive reporting pipeline."""
    t0 = time.perf_counter()

    logger.info("Step 1/4: Running Medallion & Kimball Star Schema pipeline...")
    audit_result = run_pipeline()

    logger.info("Step 2/4: Running statistical, confounding, survival & logit analysis...")
    stats_result = run_statistical_analysis()

    logger.info("Step 3/4: Generating 200-DPI executive PNG charts...")
    chart_paths = generate_all_charts()

    logger.info("Step 4/4: Generating bilingual EN & VI executive DOCX reports...")
    report_paths = generate_executive_reports()

    elapsed = time.perf_counter() - t0
    rec = audit_result["gold"]["quality_gates"]["reconciliation"]
    logger.info(
        "Pipeline complete in %.2fs | Rows=%d | Leavers=%d (%.2f%%) | Charts=%d | Reports=%d",
        elapsed,
        rec["gold_fact_rows"],
        rec["gold_attritions"],
        rec["attrition_rate_pct"],
        len(chart_paths),
        len(report_paths),
    )

    return {
        "audit": audit_result,
        "stats_metadata": stats_result["metadata"],
        "chart_paths": [str(p) for p in chart_paths],
        "report_paths": {k: str(v) for k, v in report_paths.items()},
        "elapsed_seconds": round(elapsed, 2),
    }


def main() -> None:
    """CLI entrypoint for `uv run python -m hr_analytics.run_all` and `hr-run-all`."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    summary = run_all()
    rec = summary["audit"]["gold"]["quality_gates"]["reconciliation"]
    print(
        f"[OK] End-to-end IBM HR Analytics completed in {summary['elapsed_seconds']:.2f}s | "
        f"N={rec['gold_fact_rows']:,}, Leavers={rec['gold_attritions']} ({rec['attrition_rate_pct']:.2f}%), "
        f"MonthlyIncome=${rec['gold_monthly_income_sum_usd']:,.0f}, "
        f"Charts={len(summary['chart_paths'])}, Reports={list(summary['report_paths'].values())}"
    )


if __name__ == "__main__":
    main()
