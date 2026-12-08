"""Comprehensive QA & CFO Reconciliation Test Suite for IBM HR Attrition Analytics.

Author: Bùi Nhất Phong (bnphongdata)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from unittest.mock import patch

import duckdb
import polars as pl
import pytest
from docx import Document

from hr_analytics.report_docx import AUTHOR_NAME, _save_docx_safely

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = PROJECT_ROOT / "WA_Fn-UseC_-HR-Employee-Attrition.csv"
BRONZE_PARQUET = PROJECT_ROOT / "data" / "bronze" / "hr_attrition_bronze.parquet"
SILVER_PARQUET = PROJECT_ROOT / "data" / "silver" / "hr_attrition_silver.parquet"
GOLD_DB = PROJECT_ROOT / "data" / "gold" / "hr_analytics.duckdb"
AUDIT_JSON = PROJECT_ROOT / "reports" / "outputs" / "data_quality_audit.json"
STATS_JSON = PROJECT_ROOT / "reports" / "outputs" / "statistical_summary.json"
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
DOCX_EN = PROJECT_ROOT / "reports" / "IBM_HR_Attrition_Executive_Report_EN.docx"
DOCX_VI = PROJECT_ROOT / "reports" / "IBM_HR_Attrition_Executive_Report_CEO.docx"

EXPECTED_FIGURES = [
    "01_attrition_driver_forest_wilson_ci.png",
    "02_job_role_risk_vs_replacement_cost.png",
    "03_income_tenure_distribution_forensics.png",
    "04_kaplan_meier_tenure_survival.png",
    "05_kitagawa_mix_shift_and_multivariate_odds.png",
    "06_interaction_heatmap_overtime_role_tenure.png",
]


@pytest.fixture(scope="module")
def audit_data() -> dict:
    assert AUDIT_JSON.exists(), f"Missing {AUDIT_JSON}"
    return json.loads(AUDIT_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def stats_data() -> dict:
    assert STATS_JSON.exists(), f"Missing {STATS_JSON}"
    return json.loads(STATS_JSON.read_text(encoding="utf-8"))


def test_medallion_row_and_attrition_reconciliation(audit_data: dict) -> None:
    """Verify Raw CSV, Bronze, Silver, and Gold fact reconcile to 1,470 rows and 237 leavers."""
    raw_df = pl.read_csv(RAW_CSV)
    bronze_df = pl.read_parquet(BRONZE_PARQUET)
    silver_df = pl.read_parquet(SILVER_PARQUET)

    assert raw_df.height == 1470
    assert bronze_df.height == 1470
    assert silver_df.height == 1470

    raw_leavers = raw_df.filter(pl.col("Attrition") == "Yes").height
    silver_leavers = int(silver_df["attrition_flag"].sum())
    assert raw_leavers == 237
    assert silver_leavers == 237
    assert round((silver_leavers / silver_df.height) * 100, 2) == 16.12

    rec = audit_data["gold"]["quality_gates"]["reconciliation"]
    assert rec["silver_rows"] == 1470
    assert rec["gold_fact_rows"] == 1470
    assert rec["silver_attritions"] == 237
    assert rec["gold_attritions"] == 237
    assert rec["active_headcount"] == 1233
    assert rec["attrition_rate_pct"] == 16.12
    assert rec["all_gates_passed"] is True


def test_star_schema_integrity_and_income_reconciliation() -> None:
    """Verify Star Schema PK uniqueness, sk=-1 Unknown rows, zero orphan FKs, and payroll sums."""
    silver_df = pl.read_parquet(SILVER_PARQUET)
    silver_monthly_sum = float(silver_df["monthly_income"].sum())
    silver_annual_sum = float(silver_df["annual_income"].sum())

    dim_pk_map = {
        "dim_date": "date_sk",
        "dim_department": "department_sk",
        "dim_job_role": "job_role_sk",
        "dim_education": "education_sk",
        "dim_employee": "employee_sk",
        "fact_employee_attrition": "attrition_fact_sk",
    }

    with duckdb.connect(str(GOLD_DB), read_only=True) as con:
        for table_name, pk_col in dim_pk_map.items():
            total_rows, distinct_pks = con.execute(
                f"SELECT COUNT(*), COUNT(DISTINCT {pk_col}) FROM {table_name}"
            ).fetchone()
            assert total_rows == distinct_pks, f"Duplicate PKs in {table_name}"
            assert total_rows > 0

            if table_name.startswith("dim_"):
                sentinel_count = con.execute(
                    f"SELECT COUNT(*) FROM {table_name} WHERE {pk_col} = -1"
                ).fetchone()[0]
                assert sentinel_count == 1, f"Missing sk=-1 Unknown row in {table_name}"

        fk_checks = [
            ("snapshot_date_sk", "dim_date", "date_sk"),
            ("employee_sk", "dim_employee", "employee_sk"),
            ("department_sk", "dim_department", "department_sk"),
            ("job_role_sk", "dim_job_role", "job_role_sk"),
            ("education_sk", "dim_education", "education_sk"),
        ]
        for fk_col, dim_tbl, pk_col in fk_checks:
            null_cnt = con.execute(
                f"SELECT COUNT(*) FROM fact_employee_attrition WHERE {fk_col} IS NULL"
            ).fetchone()[0]
            orphan_cnt = con.execute(
                f"""
                SELECT COUNT(*)
                FROM fact_employee_attrition f
                LEFT JOIN {dim_tbl} d ON f.{fk_col} = d.{pk_col}
                WHERE d.{pk_col} IS NULL
                """
            ).fetchone()[0]
            assert null_cnt == 0, f"NULL FK found for {fk_col}"
            assert orphan_cnt == 0, f"Orphan FK found for {fk_col}"

        gold_mo, gold_ann, gold_leavers = con.execute(
            """
            SELECT
                SUM(monthly_income),
                SUM(annual_income),
                SUM(attrition_flag)
            FROM fact_employee_attrition
            """
        ).fetchone()
        assert math.isclose(float(gold_mo), silver_monthly_sum, rel_tol=0.0, abs_tol=1e-6)
        assert math.isclose(float(gold_ann), silver_annual_sum, rel_tol=0.0, abs_tol=1e-6)
        assert int(gold_leavers) == 237


def test_statistical_summary_schema_and_invariants(stats_data: dict) -> None:
    """Verify BH-FDR q-values, Wilson CIs, Kitagawa identities, VIF, and Logistic AUC > 0.70."""
    meta = stats_data["metadata"]
    assert meta["row_count"] == 1470
    assert meta["attrition_yes_count"] == 237
    assert meta["attrition_no_count"] == 1233
    assert math.isclose(meta["attrition_rate"], 237 / 1470, rel_tol=1e-9)

    ht = stats_data["hypothesis_testing"]
    for item in ht["continuous_tests"]:
        assert 0.0 <= item["p_value"] <= 1.0
        assert 0.0 <= item["fdr_q_value"] <= 1.0
        assert -1.0 <= item["cliffs_delta"] <= 1.0

    for item in ht["categorical_tests"]:
        assert 0.0 <= item["p_value"] <= 1.0
        assert 0.0 <= item["fdr_q_value"] <= 1.0
        for sub in item["subgroups"]:
            assert 0.0 <= sub["wilson_ci_low"] <= sub["attrition_rate"] <= sub["wilson_ci_high"] <= 1.0

    for comp in stats_data["kitagawa_confounding"]["comparisons"]:
        total = comp["total_change"]
        reconstructed = comp["pure_rate_effect"] + comp["mix_shift_effect"]
        assert math.isclose(total, reconstructed, abs_tol=1e-9), (
            f"Kitagawa identity failed for {comp['id']}"
        )

    mv = stats_data["multivariate_modeling"]
    vif = mv["vif_analysis"]
    assert len(vif["final_vif"]) > 0
    assert vif["max_final_vif"] < 5.0
    cv = mv["sklearn_stratified_5fold_cv"]
    assert cv["roc_auc_mean"] > 0.70


def test_figures_and_bilingual_docx_deliverables() -> None:
    """Verify all 6 PNG charts and both bilingual DOCX reports exist, are non-empty, and reconcile."""
    for fname in EXPECTED_FIGURES:
        fpath = FIGURES_DIR / fname
        assert fpath.exists(), f"Missing figure: {fpath}"
        assert fpath.stat().st_size > 10_000, f"Figure too small: {fpath}"

    for docx_path, expected_tokens in [
        (DOCX_EN, ["1,470", "237", "16.12%", "$13,614,492", "SHRM/Gallup"]),
        (DOCX_VI, ["1,470", "237", "16.12%", "$13,614,492", "SHRM/Gallup"]),
    ]:
        assert docx_path.exists(), f"Missing DOCX: {docx_path}"
        assert docx_path.stat().st_size > 50_000, f"DOCX unexpectedly small: {docx_path}"

        doc = Document(str(docx_path))
        assert doc.core_properties.author == AUTHOR_NAME

        all_text_parts = [p.text for p in doc.paragraphs]
        for tbl in doc.tables:
            for row in tbl.rows:
                for cell in row.cells:
                    all_text_parts.append(cell.text)
        full_text = "\n".join(all_text_parts)

        for token in expected_tokens:
            assert token in full_text, f"Token '{token}' missing from {docx_path.name}"


def test_docx_windows_lock_fallback(tmp_path: Path) -> None:
    """Verify _save_docx_safely writes a timestamped fallback file when PermissionError occurs."""
    doc = Document()
    doc.add_paragraph("Lock fallback test")
    locked_target = tmp_path / "locked_report.docx"

    doc_cls = type(doc)
    original_save = doc_cls.save

    def flaky_save(self: object, path_str: str) -> None:
        if Path(path_str) == locked_target:
            raise PermissionError("Simulated Windows file lock")
        original_save(self, path_str)

    with patch.object(doc_cls, "save", new=flaky_save):
        actual_path = _save_docx_safely(doc, locked_target)

    assert actual_path != locked_target
    assert actual_path.exists()
    assert actual_path.stem.startswith("locked_report_")
    assert actual_path.stat().st_size > 0
