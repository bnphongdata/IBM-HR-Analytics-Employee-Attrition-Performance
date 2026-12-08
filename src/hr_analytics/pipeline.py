"""End-to-end Medallion (Bronze -> Silver -> Gold) & Kimball Star Schema Pipeline.

Author: Bùi Nhất Phong (bnphongdata)
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_CSV_PATH = PROJECT_ROOT / "WA_Fn-UseC_-HR-Employee-Attrition.csv"
BRONZE_PATH = PROJECT_ROOT / "data" / "bronze" / "hr_attrition_bronze.parquet"
SILVER_PATH = PROJECT_ROOT / "data" / "silver" / "hr_attrition_silver.parquet"
GOLD_DIR = PROJECT_ROOT / "data" / "gold"
GOLD_DB_PATH = GOLD_DIR / "hr_analytics.duckdb"
AUDIT_JSON_PATH = PROJECT_ROOT / "reports" / "outputs" / "data_quality_audit.json"
DATA_DICTIONARY_PATH = PROJECT_ROOT / "docs" / "data_dictionary.md"

AUTHOR_ATTRIBUTION = "Bùi Nhất Phong (bnphongdata)"
SNAPSHOT_DATE_ISO = "2024-12-31"
SNAPSHOT_DATE_SK = 20241231

EDUCATION_LABELS: dict[int, str] = {
    1: "Below College",
    2: "College",
    3: "Bachelor",
    4: "Master",
    5: "Doctor",
}

LIKERT_4_LABELS: dict[int, str] = {
    1: "Low",
    2: "Medium",
    3: "High",
    4: "Very High",
}

WORK_LIFE_LABELS: dict[int, str] = {
    1: "Bad",
    2: "Good",
    3: "Better",
    4: "Best",
}

PERFORMANCE_LABELS: dict[int, str] = {
    1: "Low",
    2: "Good",
    3: "Excellent",
    4: "Outstanding",
}

JOB_LEVEL_LABELS: dict[int, str] = {
    1: "Entry (L1)",
    2: "Junior (L2)",
    3: "Mid (L3)",
    4: "Senior (L4)",
    5: "Executive (L5)",
}

DEPARTMENT_META: dict[str, tuple[str, str]] = {
    "Human Resources": ("HR", "People & Operations"),
    "Research & Development": ("R&D", "Core R&D"),
    "Sales": ("SLS", "Commercial Revenue"),
}

ROLE_FAMILY_MAP: dict[str, str] = {
    "Healthcare Representative": "Technical & Specialist",
    "Human Resources": "People & Operations",
    "Laboratory Technician": "Technical & Specialist",
    "Manager": "Management & Leadership",
    "Manufacturing Director": "Management & Leadership",
    "Research Director": "Management & Leadership",
    "Research Scientist": "Technical & Specialist",
    "Sales Executive": "Sales & Commercial",
    "Sales Representative": "Sales & Commercial",
}

STEM_EDUCATION_FIELDS = {"Life Sciences", "Medical", "Technical Degree"}

SILVER_COLUMN_RENAMES: dict[str, str] = {
    "Age": "age",
    "Attrition": "attrition",
    "BusinessTravel": "business_travel",
    "DailyRate": "daily_rate",
    "Department": "department",
    "DistanceFromHome": "distance_from_home",
    "Education": "education",
    "EducationField": "education_field",
    "EmployeeCount": "employee_count",
    "EmployeeNumber": "employee_id",
    "EnvironmentSatisfaction": "environment_satisfaction",
    "Gender": "gender",
    "HourlyRate": "hourly_rate",
    "JobInvolvement": "job_involvement",
    "JobLevel": "job_level",
    "JobRole": "job_role",
    "JobSatisfaction": "job_satisfaction",
    "MaritalStatus": "marital_status",
    "MonthlyIncome": "monthly_income",
    "MonthlyRate": "monthly_rate",
    "NumCompaniesWorked": "num_companies_worked",
    "Over18": "over_18",
    "OverTime": "over_time",
    "PercentSalaryHike": "percent_salary_hike",
    "PerformanceRating": "performance_rating",
    "RelationshipSatisfaction": "relationship_satisfaction",
    "StandardHours": "standard_hours",
    "StockOptionLevel": "stock_option_level",
    "TotalWorkingYears": "total_working_years",
    "TrainingTimesLastYear": "training_times_last_year",
    "WorkLifeBalance": "work_life_balance",
    "YearsAtCompany": "years_at_company",
    "YearsInCurrentRole": "years_in_current_role",
    "YearsSinceLastPromotion": "years_since_last_promotion",
    "YearsWithCurrManager": "years_with_curr_manager",
}

COLUMN_DEFINITIONS: dict[tuple[str, str], tuple[str, str]] = {
    # dim_date
    ("dim_date", "date_sk"): ("Surrogate integer primary key (YYYYMMDD, or -1 for Unknown).", "Static Spine"),
    ("dim_date", "full_date"): ("Calendar date (1900-01-01 for Unknown row).", "Static Spine"),
    ("dim_date", "year"): ("Calendar year number.", "Static Spine"),
    ("dim_date", "quarter"): ("Calendar quarter number (1-4).", "Static Spine"),
    ("dim_date", "quarter_name"): ("Formatted calendar quarter (e.g., Q4-2024).", "Static Spine"),
    ("dim_date", "month_num"): ("Calendar month number (1-12).", "Static Spine"),
    ("dim_date", "month_name"): ("Full English month name.", "Static Spine"),
    ("dim_date", "day_of_month"): ("Day of month (1-31).", "Static Spine"),
    ("dim_date", "day_of_week"): ("Full weekday name.", "Static Spine"),
    ("dim_date", "is_weekend"): ("Boolean flag indicating Saturday or Sunday.", "Static Spine"),
    ("dim_date", "is_snapshot_date"): ("Boolean flag marking the HR workforce snapshot date (2024-12-31).", "Static Spine"),
    ("dim_date", "fiscal_year"): ("Fiscal year aligned with calendar year.", "Static Spine"),
    ("dim_date", "fiscal_quarter"): ("Fiscal quarter label.", "Static Spine"),
    # dim_department
    ("dim_department", "department_sk"): ("Surrogate integer primary key (-1 for Unknown).", "SCD Type 1"),
    ("dim_department", "department_name"): ("Standardized IBM HR department name.", "SCD Type 1"),
    ("dim_department", "department_code"): ("Short department code (HR, R&D, SLS, UNK).", "SCD Type 1"),
    ("dim_department", "cost_center_category"): ("Executive cost center grouping.", "SCD Type 1"),
    ("dim_department", "scd_type"): ("Slowly Changing Dimension policy tag.", "Metadata"),
    # dim_job_role
    ("dim_job_role", "job_role_sk"): ("Surrogate integer primary key (-1 for Unknown).", "SCD Type 2"),
    ("dim_job_role", "job_role"): ("Standardized job role title.", "SCD Type 2"),
    ("dim_job_role", "role_family"): ("Functional role family grouping.", "SCD Type 2"),
    ("dim_job_role", "effective_from"): ("SCD Type 2 effective start date.", "SCD Type 2 Metadata"),
    ("dim_job_role", "effective_to"): ("SCD Type 2 effective end date (9999-12-31 for current).", "SCD Type 2 Metadata"),
    ("dim_job_role", "is_current"): ("Boolean indicating active/current role version.", "SCD Type 2 Metadata"),
    ("dim_job_role", "scd_type"): ("Slowly Changing Dimension policy tag.", "Metadata"),
    # dim_education
    ("dim_education", "education_sk"): ("Surrogate integer primary key (-1 for Unknown).", "SCD Type 1"),
    ("dim_education", "education_level"): ("Ordinal education attainment code (1-5, -1 Unknown).", "SCD Type 1"),
    ("dim_education", "education_label"): ("Human-readable education attainment label.", "SCD Type 1"),
    ("dim_education", "education_field"): ("Academic specialization / field of study.", "SCD Type 1"),
    ("dim_education", "is_stem_field"): ("Boolean flag for Life Sciences, Medical, or Technical Degree.", "SCD Type 1"),
    ("dim_education", "scd_type"): ("Slowly Changing Dimension policy tag.", "Metadata"),
    # dim_employee
    ("dim_employee", "employee_sk"): ("Surrogate integer primary key (-1 for Unknown).", "Surrogate Key"),
    ("dim_employee", "employee_id"): ("Pseudonymous employee identifier mapped from EmployeeNumber.", "Natural Key"),
    ("dim_employee", "age"): ("Employee age in years at snapshot.", "SCD Type 1"),
    ("dim_employee", "age_band"): ("Standardized age cohort (18-25, 26-35, 36-45, 46-55, 56+).", "SCD Type 1"),
    ("dim_employee", "gender"): ("Self-reported gender category.", "SCD Type 1"),
    ("dim_employee", "marital_status"): ("Marital status (Single, Married, Divorced).", "SCD Type 1"),
    ("dim_employee", "business_travel"): ("Travel frequency band (Non-Travel, Travel_Rarely, Travel_Frequently).", "SCD Type 1 / 3"),
    ("dim_employee", "over_time"): ("Overtime eligibility/status string (Yes/No).", "SCD Type 1 / 3"),
    ("dim_employee", "over_time_flag"): ("Binary overtime indicator (1 = Yes, 0 = No).", "SCD Type 1 / 3"),
    ("dim_employee", "job_level"): ("Current corporate job level (1-5).", "SCD Type 3"),
    ("dim_employee", "prior_job_level"): ("SCD Type 3 placeholder storing prior job level upon promotion (NULL on baseline snapshot).", "SCD Type 3"),
    ("dim_employee", "job_level_label"): ("Descriptive job level label (Entry L1 to Executive L5).", "SCD Type 3"),
    ("dim_employee", "stock_option_level"): ("Equity grant tier (0-3).", "SCD Type 1"),
    ("dim_employee", "distance_from_home"): ("Commute distance from home in miles/km units.", "SCD Type 1"),
    ("dim_employee", "num_companies_worked"): ("Count of prior employers.", "SCD Type 1"),
    ("dim_employee", "total_working_years"): ("Total career experience in years.", "SCD Type 1"),
    ("dim_employee", "training_times_last_year"): ("Completed training sessions in prior 12 months.", "SCD Type 1"),
    ("dim_employee", "years_at_company"): ("Company tenure in years.", "SCD Type 1"),
    ("dim_employee", "tenure_band"): ("Standardized company tenure band (0-1 yrs, 2-4 yrs, 5-9 yrs, 10+ yrs).", "SCD Type 1"),
    ("dim_employee", "years_in_current_role"): ("Years spent in current role.", "SCD Type 1"),
    ("dim_employee", "years_since_last_promotion"): ("Years elapsed since last promotion.", "SCD Type 1"),
    ("dim_employee", "years_with_curr_manager"): ("Years reporting to current manager.", "SCD Type 1"),
    ("dim_employee", "income_band"): ("Canonical monthly income tier (<$3k, $3k-$5,999, $6k-$9,999, $10k+).", "SCD Type 1"),
    ("dim_employee", "environment_satisfaction"): ("Survey environment satisfaction score (1-4).", "SCD Type 1"),
    ("dim_employee", "job_satisfaction"): ("Survey job satisfaction score (1-4).", "SCD Type 1"),
    ("dim_employee", "relationship_satisfaction"): ("Survey relationship satisfaction score (1-4).", "SCD Type 1"),
    ("dim_employee", "work_life_balance"): ("Survey work-life balance score (1-4).", "SCD Type 1"),
    ("dim_employee", "job_involvement"): ("Survey job involvement score (1-4).", "SCD Type 1"),
    ("dim_employee", "performance_rating"): ("Annual performance rating (3-4 in observed dataset).", "SCD Type 1"),
    ("dim_employee", "scd_policy_note"): ("Documentation of SCD Type 1 overwrite vs SCD Type 3 prior-state tracking.", "Metadata"),
    # fact_employee_attrition
    ("fact_employee_attrition", "attrition_fact_sk"): ("Surrogate integer primary key for fact grain (1 row = 1 employee snapshot).", "Fact PK"),
    ("fact_employee_attrition", "snapshot_date_sk"): ("Foreign key to dim_date.date_sk (20241231).", "Fact FK"),
    ("fact_employee_attrition", "employee_sk"): ("Foreign key to dim_employee.employee_sk.", "Fact FK"),
    ("fact_employee_attrition", "department_sk"): ("Foreign key to dim_department.department_sk.", "Fact FK"),
    ("fact_employee_attrition", "job_role_sk"): ("Foreign key to dim_job_role.job_role_sk.", "Fact FK"),
    ("fact_employee_attrition", "education_sk"): ("Foreign key to dim_education.education_sk.", "Fact FK"),
    ("fact_employee_attrition", "employee_id"): ("Degenerate natural employee identifier for audit reconciliation.", "Degenerate Dim"),
    ("fact_employee_attrition", "headcount"): ("Additive employee headcount measure (always 1 per snapshot row).", "Additive Fact"),
    ("fact_employee_attrition", "attrition_flag"): ("Binary attrition indicator (1 = Yes / Leaver, 0 = No / Active).", "Additive Fact"),
    ("fact_employee_attrition", "over_time_flag"): ("Binary overtime indicator (1 = Yes, 0 = No).", "Semi-Additive Flag"),
    ("fact_employee_attrition", "job_level"): ("Corporate job level (1-5) at snapshot.", "Fact Attribute"),
    ("fact_employee_attrition", "age"): ("Employee age in years at snapshot.", "Fact Attribute"),
    ("fact_employee_attrition", "years_at_company"): ("Company tenure in years at snapshot.", "Fact Measure"),
    ("fact_employee_attrition", "total_working_years"): ("Total career experience in years.", "Fact Measure"),
    ("fact_employee_attrition", "distance_from_home"): ("Commute distance in miles/km.", "Fact Measure"),
    ("fact_employee_attrition", "percent_salary_hike"): ("Most recent salary hike percentage.", "Fact Measure"),
    ("fact_employee_attrition", "monthly_income"): ("Canonical monthly base compensation in USD (verified against JobLevel r=0.95).", "Additive Fact"),
    ("fact_employee_attrition", "annual_income"): ("Canonical annualized compensation in USD (monthly_income * 12).", "Additive Fact"),
    ("fact_employee_attrition", "est_replacement_cost_low_usd"): ("Benchmark scenario replacement cost (0.5x annual_income * attrition_flag; $0 for active).", "Benchmark Scenario"),
    ("fact_employee_attrition", "est_replacement_cost_mid_usd"): ("Benchmark scenario replacement cost (1.0x annual_income * attrition_flag; $0 for active).", "Benchmark Scenario"),
    ("fact_employee_attrition", "est_replacement_cost_high_usd"): ("Benchmark scenario replacement cost (1.5x annual_income * attrition_flag; $0 for active).", "Benchmark Scenario"),
    ("fact_employee_attrition", "replacement_cost_basis"): ("Explicit benchmark provenance note tagging SHRM/Gallup multiplier assumptions.", "Metadata"),
}


def _compute_row_hash(row: dict[str, Any], raw_columns: list[str]) -> str:
    payload = "|".join(f"{col}={row[col]}" for col in raw_columns)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_bronze(raw_csv_path: Path = RAW_CSV_PATH, bronze_path: Path = BRONZE_PATH) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Ingest raw CSV into Bronze Parquet with ingestion lineage and SHA-256 row hash."""
    if not raw_csv_path.exists():
        raise FileNotFoundError(f"Raw dataset not found: {raw_csv_path}")

    df_raw = pl.read_csv(raw_csv_path)
    raw_columns = list(df_raw.columns)
    ingested_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    batch_id = f"ibm_hr_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"

    hashes = [_compute_row_hash(row, raw_columns) for row in df_raw.iter_rows(named=True)]
    df_bronze = df_raw.with_columns(
        [
            pl.lit(ingested_at).alias("_ingested_at"),
            pl.lit(raw_csv_path.name).alias("_source_file"),
            pl.lit(batch_id).alias("_batch_id"),
            pl.Series("_row_hash", hashes, dtype=pl.Utf8),
        ]
    )

    bronze_path.parent.mkdir(parents=True, exist_ok=True)
    df_bronze.write_parquet(bronze_path)

    bronze_meta = {
        "source_file": raw_csv_path.name,
        "bronze_path": str(bronze_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "row_count": df_bronze.height,
        "raw_column_count": len(raw_columns),
        "bronze_column_count": df_bronze.width,
        "ingested_at_utc": ingested_at,
        "batch_id": batch_id,
        "unique_row_hashes": df_bronze["_row_hash"].n_unique(),
    }
    return df_bronze, bronze_meta


def _scan_pii(df: pl.DataFrame) -> dict[str, Any]:
    """Verify absence of direct PII fields and classify pseudonymous IDs."""
    pii_name_patterns = re.compile(
        r"(name|email|mail|phone|mobile|ssn|social_security|passport|address|street|birth|dob)",
        re.IGNORECASE,
    )
    flagged_columns = [c for c in df.columns if pii_name_patterns.search(c)]
    email_regex = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    ssn_regex = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

    value_hits: dict[str, int] = {}
    for col in df.columns:
        if df[col].dtype == pl.Utf8:
            vals = df[col].drop_nulls().to_list()
            hits = sum(1 for v in vals if email_regex.search(v) or ssn_regex.search(v))
            if hits > 0:
                value_hits[col] = hits

    return {
        "direct_pii_columns_detected": flagged_columns,
        "regex_pii_value_hits": value_hits,
        "pseudonymous_identifier": "employee_id (mapped from EmployeeNumber)",
        "pii_status": "PASS_NO_DIRECT_PII" if not flagged_columns and not value_hits else "REVIEW_REQUIRED",
    }


def _verify_synthetic_rate_trap(df: pl.DataFrame) -> dict[str, Any]:
    """Quantify discrepancy between DailyRate/HourlyRate/MonthlyRate and canonical MonthlyIncome."""
    stats_out: dict[str, Any] = {
        "canonical_pay_measure": "monthly_income",
        "rationale": (
            "MonthlyIncome exhibits strong monotonic structural validity with JobLevel "
            "and TotalWorkingYears, whereas DailyRate, HourlyRate, and MonthlyRate show near-zero "
            "correlation with MonthlyIncome and fail standard calendar/hourly arithmetic reconciliation."
        ),
        "correlations_with_monthly_income": {},
        "discrepancy_checks": {},
    }

    for col in ["daily_rate", "hourly_rate", "monthly_rate", "job_level", "total_working_years"]:
        corr = float(df.select(pl.corr(col, "monthly_income")).item())
        stats_out["correlations_with_monthly_income"][col] = round(corr, 4)

    implied_daily_monthly = df.select((pl.col("daily_rate") * 21.67) / pl.col("monthly_income")).to_series()
    implied_hourly_monthly = df.select((pl.col("hourly_rate") * 173.33) / pl.col("monthly_income")).to_series()
    monthly_rate_ratio = df.select(pl.col("monthly_rate") / pl.col("monthly_income")).to_series()
    daily_vs_hourly_ratio = df.select(pl.col("daily_rate") / (pl.col("hourly_rate") * 8.0)).to_series()

    stats_out["discrepancy_checks"] = {
        "daily_rate_x_21_67_over_monthly_income_median_ratio": round(float(implied_daily_monthly.median()), 4),
        "hourly_rate_x_173_33_over_monthly_income_median_ratio": round(float(implied_hourly_monthly.median()), 4),
        "monthly_rate_over_monthly_income_median_ratio": round(float(monthly_rate_ratio.median()), 4),
        "daily_rate_over_hourly_rate_x_8_median_ratio": round(float(daily_vs_hourly_ratio.median()), 4),
        "mean_monthly_income_usd": round(float(df["monthly_income"].mean()), 2),
        "mean_monthly_rate_raw": round(float(df["monthly_rate"].mean()), 2),
        "mean_implied_monthly_from_daily_21_67": round(float((df["daily_rate"] * 21.67).mean()), 2),
        "mean_implied_monthly_from_hourly_173_33": round(float((df["hourly_rate"] * 173.33).mean()), 2),
    }
    return stats_out


def build_silver(df_bronze: pl.DataFrame, silver_path: Path = SILVER_PATH) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Standardize Bronze into Silver Parquet with canonical flags, bands, and forensic audits."""
    raw_cols = list(SILVER_COLUMN_RENAMES.keys())
    zero_variance_raw: list[dict[str, Any]] = []
    for col in raw_cols:
        n_uniq = df_bronze[col].n_unique()
        if n_uniq <= 1:
            zero_variance_raw.append(
                {
                    "raw_column": col,
                    "silver_column": SILVER_COLUMN_RENAMES[col],
                    "unique_count": n_uniq,
                    "constant_value": df_bronze[col][0],
                    "action": "Retained in Silver for audit completeness; flagged for exclusion in Gold & modeling.",
                }
            )

    null_counts_raw = {col: int(df_bronze[col].null_count()) for col in raw_cols if df_bronze[col].null_count() > 0}
    duplicate_emp_count = df_bronze.height - df_bronze["EmployeeNumber"].n_unique()

    df_silver = (
        df_bronze.rename(SILVER_COLUMN_RENAMES)
        .with_columns(
            [
                pl.when(pl.col("attrition") == "Yes").then(1).otherwise(0).cast(pl.Int64).alias("attrition_flag"),
                pl.when(pl.col("over_time") == "Yes").then(1).otherwise(0).cast(pl.Int64).alias("over_time_flag"),
                (pl.col("monthly_income") * 12).cast(pl.Int64).alias("annual_income"),
                pl.col("education")
                .replace_strict(EDUCATION_LABELS, default="Unknown")
                .alias("education_label"),
                pl.col("job_level")
                .replace_strict(JOB_LEVEL_LABELS, default="Unknown")
                .alias("job_level_label"),
                pl.col("environment_satisfaction")
                .replace_strict(LIKERT_4_LABELS, default="Unknown")
                .alias("environment_satisfaction_label"),
                pl.col("job_satisfaction")
                .replace_strict(LIKERT_4_LABELS, default="Unknown")
                .alias("job_satisfaction_label"),
                pl.col("relationship_satisfaction")
                .replace_strict(LIKERT_4_LABELS, default="Unknown")
                .alias("relationship_satisfaction_label"),
                pl.col("job_involvement")
                .replace_strict(LIKERT_4_LABELS, default="Unknown")
                .alias("job_involvement_label"),
                pl.col("work_life_balance")
                .replace_strict(WORK_LIFE_LABELS, default="Unknown")
                .alias("work_life_balance_label"),
                pl.col("performance_rating")
                .replace_strict(PERFORMANCE_LABELS, default="Unknown")
                .alias("performance_rating_label"),
                pl.when(pl.col("years_at_company") <= 1)
                .then(pl.lit("0-1 yrs"))
                .when(pl.col("years_at_company") <= 4)
                .then(pl.lit("2-4 yrs"))
                .when(pl.col("years_at_company") <= 9)
                .then(pl.lit("5-9 yrs"))
                .otherwise(pl.lit("10+ yrs"))
                .alias("tenure_band"),
                pl.when(pl.col("monthly_income") < 3000)
                .then(pl.lit("< $3,000"))
                .when(pl.col("monthly_income") < 6000)
                .then(pl.lit("$3,000-$5,999"))
                .when(pl.col("monthly_income") < 10000)
                .then(pl.lit("$6,000-$9,999"))
                .otherwise(pl.lit("$10,000+"))
                .alias("income_band"),
                pl.when(pl.col("age") <= 25)
                .then(pl.lit("18-25"))
                .when(pl.col("age") <= 35)
                .then(pl.lit("26-35"))
                .when(pl.col("age") <= 45)
                .then(pl.lit("36-45"))
                .when(pl.col("age") <= 55)
                .then(pl.lit("46-55"))
                .otherwise(pl.lit("56+"))
                .alias("age_band"),
                pl.lit(datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")).alias("_silver_processed_at"),
            ]
        )
    )

    silver_path.parent.mkdir(parents=True, exist_ok=True)
    df_silver.write_parquet(silver_path)

    pii_audit = _scan_pii(df_silver)
    rate_trap_audit = _verify_synthetic_rate_trap(df_silver)

    silver_meta = {
        "silver_path": str(silver_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "row_count": df_silver.height,
        "column_count": df_silver.width,
        "null_counts_nonzero": null_counts_raw,
        "duplicate_employee_ids": duplicate_emp_count,
        "zero_variance_columns": zero_variance_raw,
        "pii_audit": pii_audit,
        "synthetic_rate_trap_audit": rate_trap_audit,
        "total_monthly_income_usd": int(df_silver["monthly_income"].sum()),
        "total_annual_income_usd": int(df_silver["annual_income"].sum()),
        "total_attritions": int(df_silver["attrition_flag"].sum()),
        "attrition_rate_pct": round(float(df_silver["attrition_flag"].mean()) * 100.0, 2),
    }
    return df_silver, silver_meta


def _build_dim_date_sql(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE OR REPLACE TABLE dim_date AS
        WITH calendar_spine AS (
            SELECT
                CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_sk,
                CAST(d AS DATE) AS full_date,
                CAST(extract('year' FROM d) AS INTEGER) AS year,
                CAST(extract('quarter' FROM d) AS INTEGER) AS quarter,
                'Q' || CAST(extract('quarter' FROM d) AS VARCHAR) || '-' || CAST(extract('year' FROM d) AS VARCHAR) AS quarter_name,
                CAST(extract('month' FROM d) AS INTEGER) AS month_num,
                strftime(d, '%B') AS month_name,
                CAST(extract('day' FROM d) AS INTEGER) AS day_of_month,
                strftime(d, '%A') AS day_of_week,
                extract('dow' FROM d) IN (0, 6) AS is_weekend,
                CAST(d AS DATE) = DATE '2024-12-31' AS is_snapshot_date,
                CAST(extract('year' FROM d) AS INTEGER) AS fiscal_year,
                'FY' || CAST(extract('year' FROM d) AS VARCHAR) || '-Q' || CAST(extract('quarter' FROM d) AS VARCHAR) AS fiscal_quarter
            FROM generate_series(DATE '2024-01-01', DATE '2024-12-31', INTERVAL '1 day') AS t(d)
        )
        SELECT
            -1 AS date_sk,
            DATE '1900-01-01' AS full_date,
            -1 AS year,
            -1 AS quarter,
            'Unknown' AS quarter_name,
            -1 AS month_num,
            'Unknown' AS month_name,
            -1 AS day_of_month,
            'Unknown' AS day_of_week,
            FALSE AS is_weekend,
            FALSE AS is_snapshot_date,
            -1 AS fiscal_year,
            'Unknown' AS fiscal_quarter
        UNION ALL
        SELECT * FROM calendar_spine
        ORDER BY date_sk;
        """
    )


def build_gold(
    df_silver: pl.DataFrame,
    gold_dir: Path = GOLD_DIR,
    db_path: Path = GOLD_DB_PATH,
) -> dict[str, Any]:
    """Construct Kimball Star Schema in DuckDB and export Parquet dimension/fact tables."""
    gold_dir.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    try:
        con.register("silver_stage", df_silver.to_arrow())

        # 1. dim_date (calendar spine + sk = -1 Unknown)
        _build_dim_date_sql(con)

        # 2. dim_department (SCD Type 1 + sk = -1 Unknown)
        depts = sorted(df_silver["department"].unique().to_list())
        dept_rows: list[tuple[int, str, str, str, str]] = [
            (-1, "Unknown", "UNK", "Unknown", "SCD Type 1")
        ]
        for idx, dept in enumerate(depts, start=1):
            code, cost_cat = DEPARTMENT_META.get(dept, ("OTH", "Other"))
            dept_rows.append((idx, dept, code, cost_cat, "SCD Type 1"))

        con.execute(
            """
            CREATE OR REPLACE TABLE dim_department (
                department_sk INTEGER PRIMARY KEY,
                department_name VARCHAR NOT NULL,
                department_code VARCHAR NOT NULL,
                cost_center_category VARCHAR NOT NULL,
                scd_type VARCHAR NOT NULL
            );
            """
        )
        con.executemany("INSERT INTO dim_department VALUES (?, ?, ?, ?, ?);", dept_rows)

        # 3. dim_job_role (SCD Type 2 metadata + sk = -1 Unknown)
        roles = sorted(df_silver["job_role"].unique().to_list())
        role_rows: list[tuple[int, str, str, str, str, bool, str]] = [
            (-1, "Unknown", "Unknown", "1900-01-01", "9999-12-31", True, "SCD Type 2")
        ]
        for idx, role in enumerate(roles, start=1):
            family = ROLE_FAMILY_MAP.get(role, "Other")
            role_rows.append((idx, role, family, "2020-01-01", "9999-12-31", True, "SCD Type 2"))

        con.execute(
            """
            CREATE OR REPLACE TABLE dim_job_role (
                job_role_sk INTEGER PRIMARY KEY,
                job_role VARCHAR NOT NULL,
                role_family VARCHAR NOT NULL,
                effective_from DATE NOT NULL,
                effective_to DATE NOT NULL,
                is_current BOOLEAN NOT NULL,
                scd_type VARCHAR NOT NULL
            );
            """
        )
        con.executemany(
            "INSERT INTO dim_job_role VALUES (?, ?, ?, CAST(? AS DATE), CAST(? AS DATE), ?, ?);",
            role_rows,
        )

        # 4. dim_education (SCD Type 1 + sk = -1 Unknown)
        edu_combos = (
            df_silver.select(["education", "education_label", "education_field"])
            .unique()
            .sort(["education", "education_field"])
            .iter_rows(named=True)
        )
        edu_rows: list[tuple[int, int, str, str, bool, str]] = [
            (-1, -1, "Unknown", "Unknown", False, "SCD Type 1")
        ]
        for idx, row in enumerate(edu_combos, start=1):
            edu_rows.append(
                (
                    idx,
                    int(row["education"]),
                    str(row["education_label"]),
                    str(row["education_field"]),
                    row["education_field"] in STEM_EDUCATION_FIELDS,
                    "SCD Type 1",
                )
            )

        con.execute(
            """
            CREATE OR REPLACE TABLE dim_education (
                education_sk INTEGER PRIMARY KEY,
                education_level INTEGER NOT NULL,
                education_label VARCHAR NOT NULL,
                education_field VARCHAR NOT NULL,
                is_stem_field BOOLEAN NOT NULL,
                scd_type VARCHAR NOT NULL
            );
            """
        )
        con.executemany("INSERT INTO dim_education VALUES (?, ?, ?, ?, ?, ?);", edu_rows)

        # 5. dim_employee (SCD Type 1/3 notes + sk = -1 Unknown)
        con.execute(
            """
            CREATE OR REPLACE TABLE dim_employee (
                employee_sk INTEGER PRIMARY KEY,
                employee_id INTEGER NOT NULL,
                age INTEGER,
                age_band VARCHAR NOT NULL,
                gender VARCHAR NOT NULL,
                marital_status VARCHAR NOT NULL,
                business_travel VARCHAR NOT NULL,
                over_time VARCHAR NOT NULL,
                over_time_flag INTEGER,
                job_level INTEGER,
                prior_job_level INTEGER,
                job_level_label VARCHAR NOT NULL,
                stock_option_level INTEGER,
                distance_from_home INTEGER,
                num_companies_worked INTEGER,
                total_working_years INTEGER,
                training_times_last_year INTEGER,
                years_at_company INTEGER,
                tenure_band VARCHAR NOT NULL,
                years_in_current_role INTEGER,
                years_since_last_promotion INTEGER,
                years_with_curr_manager INTEGER,
                income_band VARCHAR NOT NULL,
                environment_satisfaction INTEGER,
                job_satisfaction INTEGER,
                relationship_satisfaction INTEGER,
                work_life_balance INTEGER,
                job_involvement INTEGER,
                performance_rating INTEGER,
                scd_policy_note VARCHAR NOT NULL
            );
            """
        )
        con.execute(
            """
            INSERT INTO dim_employee
            SELECT
                -1 AS employee_sk,
                -1 AS employee_id,
                NULL AS age,
                'Unknown' AS age_band,
                'Unknown' AS gender,
                'Unknown' AS marital_status,
                'Unknown' AS business_travel,
                'Unknown' AS over_time,
                NULL AS over_time_flag,
                NULL AS job_level,
                NULL AS prior_job_level,
                'Unknown' AS job_level_label,
                NULL AS stock_option_level,
                NULL AS distance_from_home,
                NULL AS num_companies_worked,
                NULL AS total_working_years,
                NULL AS training_times_last_year,
                NULL AS years_at_company,
                'Unknown' AS tenure_band,
                NULL AS years_in_current_role,
                NULL AS years_since_last_promotion,
                NULL AS years_with_curr_manager,
                'Unknown' AS income_band,
                NULL AS environment_satisfaction,
                NULL AS job_satisfaction,
                NULL AS relationship_satisfaction,
                NULL AS work_life_balance,
                NULL AS job_involvement,
                NULL AS performance_rating,
                'Unknown member sentinel row (sk = -1)' AS scd_policy_note
            UNION ALL
            SELECT
                CAST(ROW_NUMBER() OVER (ORDER BY employee_id) AS INTEGER) AS employee_sk,
                CAST(employee_id AS INTEGER) AS employee_id,
                CAST(age AS INTEGER) AS age,
                age_band,
                gender,
                marital_status,
                business_travel,
                over_time,
                CAST(over_time_flag AS INTEGER) AS over_time_flag,
                CAST(job_level AS INTEGER) AS job_level,
                CAST(NULL AS INTEGER) AS prior_job_level,
                job_level_label,
                CAST(stock_option_level AS INTEGER) AS stock_option_level,
                CAST(distance_from_home AS INTEGER) AS distance_from_home,
                CAST(num_companies_worked AS INTEGER) AS num_companies_worked,
                CAST(total_working_years AS INTEGER) AS total_working_years,
                CAST(training_times_last_year AS INTEGER) AS training_times_last_year,
                CAST(years_at_company AS INTEGER) AS years_at_company,
                tenure_band,
                CAST(years_in_current_role AS INTEGER) AS years_in_current_role,
                CAST(years_since_last_promotion AS INTEGER) AS years_since_last_promotion,
                CAST(years_with_curr_manager AS INTEGER) AS years_with_curr_manager,
                income_band,
                CAST(environment_satisfaction AS INTEGER) AS environment_satisfaction,
                CAST(job_satisfaction AS INTEGER) AS job_satisfaction,
                CAST(relationship_satisfaction AS INTEGER) AS relationship_satisfaction,
                CAST(work_life_balance AS INTEGER) AS work_life_balance,
                CAST(job_involvement AS INTEGER) AS job_involvement,
                CAST(performance_rating AS INTEGER) AS performance_rating,
                'SCD Type 1 overwrite (demographics/surveys); SCD Type 3 prior_job_level retained for promotions' AS scd_policy_note
            FROM silver_stage
            ORDER BY employee_sk;
            """
        )

        # 6. fact_employee_attrition (Grain: 1 row = 1 employee snapshot; FKs never NULL)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE fact_employee_attrition (
                attrition_fact_sk INTEGER PRIMARY KEY,
                snapshot_date_sk INTEGER NOT NULL,
                employee_sk INTEGER NOT NULL,
                department_sk INTEGER NOT NULL,
                job_role_sk INTEGER NOT NULL,
                education_sk INTEGER NOT NULL,
                employee_id INTEGER NOT NULL,
                headcount INTEGER NOT NULL,
                attrition_flag INTEGER NOT NULL,
                over_time_flag INTEGER NOT NULL,
                job_level INTEGER NOT NULL,
                age INTEGER NOT NULL,
                years_at_company INTEGER NOT NULL,
                total_working_years INTEGER NOT NULL,
                distance_from_home INTEGER NOT NULL,
                percent_salary_hike INTEGER NOT NULL,
                monthly_income DOUBLE NOT NULL,
                annual_income DOUBLE NOT NULL,
                est_replacement_cost_low_usd DOUBLE NOT NULL,
                est_replacement_cost_mid_usd DOUBLE NOT NULL,
                est_replacement_cost_high_usd DOUBLE NOT NULL,
                replacement_cost_basis VARCHAR NOT NULL
            );

            INSERT INTO fact_employee_attrition
            SELECT
                CAST(ROW_NUMBER() OVER (ORDER BY s.employee_id) AS INTEGER) AS attrition_fact_sk,
                {SNAPSHOT_DATE_SK} AS snapshot_date_sk,
                COALESCE(e.employee_sk, -1) AS employee_sk,
                COALESCE(d.department_sk, -1) AS department_sk,
                COALESCE(jr.job_role_sk, -1) AS job_role_sk,
                COALESCE(ed.education_sk, -1) AS education_sk,
                CAST(s.employee_id AS INTEGER) AS employee_id,
                1 AS headcount,
                CAST(s.attrition_flag AS INTEGER) AS attrition_flag,
                CAST(s.over_time_flag AS INTEGER) AS over_time_flag,
                CAST(s.job_level AS INTEGER) AS job_level,
                CAST(s.age AS INTEGER) AS age,
                CAST(s.years_at_company AS INTEGER) AS years_at_company,
                CAST(s.total_working_years AS INTEGER) AS total_working_years,
                CAST(s.distance_from_home AS INTEGER) AS distance_from_home,
                CAST(s.percent_salary_hike AS INTEGER) AS percent_salary_hike,
                CAST(s.monthly_income AS DOUBLE) AS monthly_income,
                CAST(s.annual_income AS DOUBLE) AS annual_income,
                ROUND(CAST(s.annual_income AS DOUBLE) * 0.5 * CAST(s.attrition_flag AS DOUBLE), 2) AS est_replacement_cost_low_usd,
                ROUND(CAST(s.annual_income AS DOUBLE) * 1.0 * CAST(s.attrition_flag AS DOUBLE), 2) AS est_replacement_cost_mid_usd,
                ROUND(CAST(s.annual_income AS DOUBLE) * 1.5 * CAST(s.attrition_flag AS DOUBLE), 2) AS est_replacement_cost_high_usd,
                'SHRM/Gallup Benchmark Scenario (0.5x / 1.0x / 1.5x annual_income for leavers)' AS replacement_cost_basis
            FROM silver_stage AS s
            LEFT JOIN dim_employee AS e
                ON s.employee_id = e.employee_id
            LEFT JOIN dim_department AS d
                ON s.department = d.department_name
            LEFT JOIN dim_job_role AS jr
                ON s.job_role = jr.job_role AND jr.is_current = TRUE
            LEFT JOIN dim_education AS ed
                ON s.education = ed.education_level AND s.education_field = ed.education_field
            ORDER BY s.employee_id;
            """
        )

        # Analytical conformed view joining fact + all dimensions for BI consumption
        con.execute(
            """
            CREATE OR REPLACE VIEW vw_employee_attrition_mart AS
            SELECT
                f.attrition_fact_sk,
                dt.full_date AS snapshot_date,
                f.employee_id,
                f.headcount,
                f.attrition_flag,
                CASE WHEN f.attrition_flag = 1 THEN 'Yes' ELSE 'No' END AS attrition,
                d.department_name AS department,
                d.department_code,
                d.cost_center_category,
                jr.job_role,
                jr.role_family,
                ed.education_level,
                ed.education_label,
                ed.education_field,
                ed.is_stem_field,
                e.age_band,
                e.gender,
                e.marital_status,
                e.business_travel,
                e.over_time,
                f.over_time_flag,
                f.job_level,
                e.job_level_label,
                e.stock_option_level,
                e.tenure_band,
                e.income_band,
                e.environment_satisfaction,
                e.job_satisfaction,
                e.relationship_satisfaction,
                e.work_life_balance,
                e.job_involvement,
                e.performance_rating,
                f.age,
                f.years_at_company,
                f.total_working_years,
                f.distance_from_home,
                f.percent_salary_hike,
                f.monthly_income,
                f.annual_income,
                f.est_replacement_cost_low_usd,
                f.est_replacement_cost_mid_usd,
                f.est_replacement_cost_high_usd,
                f.replacement_cost_basis
            FROM fact_employee_attrition AS f
            JOIN dim_date AS dt ON f.snapshot_date_sk = dt.date_sk
            JOIN dim_employee AS e ON f.employee_sk = e.employee_sk
            JOIN dim_department AS d ON f.department_sk = d.department_sk
            JOIN dim_job_role AS jr ON f.job_role_sk = jr.job_role_sk
            JOIN dim_education AS ed ON f.education_sk = ed.education_sk;
            """
        )

        tables = [
            "dim_date",
            "dim_department",
            "dim_job_role",
            "dim_education",
            "dim_employee",
            "fact_employee_attrition",
        ]
        parquet_exports: dict[str, str] = {}
        table_row_counts: dict[str, int] = {}
        for tbl in tables:
            out_pq = gold_dir / f"{tbl}.parquet"
            con.execute(f"COPY {tbl} TO '{out_pq.as_posix()}' (FORMAT PARQUET);")
            parquet_exports[tbl] = str(out_pq.relative_to(PROJECT_ROOT)).replace("\\", "/")
            table_row_counts[tbl] = int(con.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])

        # Run strict Data Quality Gates in DuckDB
        dq_gates = run_gold_quality_gates(con, df_silver)

    finally:
        con.close()

    return {
        "duckdb_path": str(db_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "parquet_exports": parquet_exports,
        "table_row_counts": table_row_counts,
        "quality_gates": dq_gates,
    }


def run_gold_quality_gates(con: duckdb.DuckDBPyConnection, df_silver: pl.DataFrame) -> dict[str, Any]:
    """Execute strict Kimball Star Schema & numeric reconciliation quality gates."""
    pk_checks = {
        "dim_date": "date_sk",
        "dim_department": "department_sk",
        "dim_job_role": "job_role_sk",
        "dim_education": "education_sk",
        "dim_employee": "employee_sk",
        "fact_employee_attrition": "attrition_fact_sk",
    }
    pk_results: dict[str, dict[str, Any]] = {}
    for tbl, pk_col in pk_checks.items():
        total_rows, distinct_pks = con.execute(
            f"SELECT COUNT(*), COUNT(DISTINCT {pk_col}) FROM {tbl};"
        ).fetchone()
        if total_rows != distinct_pks:
            raise ValueError(f"PK uniqueness failed on {tbl}.{pk_col}: {total_rows} != {distinct_pks}")
        pk_results[tbl] = {
            "pk_column": pk_col,
            "total_rows": int(total_rows),
            "distinct_pks": int(distinct_pks),
            "unique_pk_pass": True,
        }

    # Verify sk = -1 Unknown row exists on every dimension
    unknown_row_checks: dict[str, bool] = {}
    for dim_tbl, pk_col in list(pk_checks.items())[:-1]:
        cnt = con.execute(f"SELECT COUNT(*) FROM {dim_tbl} WHERE {pk_col} = -1;").fetchone()[0]
        if cnt != 1:
            raise ValueError(f"Missing sk = -1 Unknown row on {dim_tbl}.{pk_col}")
        unknown_row_checks[dim_tbl] = True

    # Verify zero NULL FKs and zero orphan FKs
    fk_specs = [
        ("snapshot_date_sk", "dim_date", "date_sk"),
        ("employee_sk", "dim_employee", "employee_sk"),
        ("department_sk", "dim_department", "department_sk"),
        ("job_role_sk", "dim_job_role", "job_role_sk"),
        ("education_sk", "dim_education", "education_sk"),
    ]
    fk_results: dict[str, dict[str, int]] = {}
    for fk_col, dim_tbl, dim_pk in fk_specs:
        null_cnt = con.execute(
            f"SELECT COUNT(*) FROM fact_employee_attrition WHERE {fk_col} IS NULL;"
        ).fetchone()[0]
        orphan_cnt = con.execute(
            f"""
            SELECT COUNT(*)
            FROM fact_employee_attrition AS f
            LEFT JOIN {dim_tbl} AS d ON f.{fk_col} = d.{dim_pk}
            WHERE d.{dim_pk} IS NULL;
            """
        ).fetchone()[0]
        if null_cnt != 0 or orphan_cnt != 0:
            raise ValueError(f"FK integrity failure on {fk_col}: null={null_cnt}, orphan={orphan_cnt}")
        fk_results[fk_col] = {"null_count": int(null_cnt), "orphan_count": int(orphan_cnt)}

    # Metric reconciliations
    gold_fact_rows, gold_attritions, gold_monthly_sum, gold_annual_sum, low_sum, mid_sum, high_sum = con.execute(
        """
        SELECT
            COUNT(*),
            SUM(attrition_flag),
            SUM(monthly_income),
            SUM(annual_income),
            SUM(est_replacement_cost_low_usd),
            SUM(est_replacement_cost_mid_usd),
            SUM(est_replacement_cost_high_usd)
        FROM fact_employee_attrition;
        """
    ).fetchone()

    silver_rows = df_silver.height
    silver_attritions = int(df_silver["attrition_flag"].sum())
    silver_monthly_sum = float(df_silver["monthly_income"].sum())
    silver_annual_sum = float(df_silver["annual_income"].sum())
    leaver_annual_sum = float(df_silver.filter(pl.col("attrition_flag") == 1)["annual_income"].sum())

    if not (silver_rows == gold_fact_rows == 1470):
        raise ValueError(f"Row reconciliation failed: silver={silver_rows}, gold={gold_fact_rows}")
    if not (silver_attritions == gold_attritions == 237):
        raise ValueError(f"Attrition reconciliation failed: silver={silver_attritions}, gold={gold_attritions}")
    if abs(silver_monthly_sum - float(gold_monthly_sum)) > 1e-6:
        raise ValueError(f"Monthly income reconciliation failed: silver={silver_monthly_sum}, gold={gold_monthly_sum}")
    if abs(silver_annual_sum - float(gold_annual_sum)) > 1e-6:
        raise ValueError(f"Annual income reconciliation failed: silver={silver_annual_sum}, gold={gold_annual_sum}")
    if abs(float(mid_sum) - leaver_annual_sum) > 1e-6:
        raise ValueError(f"Mid replacement cost reconciliation failed: mid={mid_sum}, leaver_annual={leaver_annual_sum}")

    return {
        "pk_uniqueness": pk_results,
        "unknown_sentinel_rows_present": unknown_row_checks,
        "fk_integrity": fk_results,
        "reconciliation": {
            "silver_rows": silver_rows,
            "gold_fact_rows": int(gold_fact_rows),
            "silver_attritions": silver_attritions,
            "gold_attritions": int(gold_attritions),
            "active_headcount": int(gold_fact_rows - gold_attritions),
            "attrition_rate_pct": round(float(gold_attritions) / float(gold_fact_rows) * 100.0, 2),
            "silver_monthly_income_sum_usd": silver_monthly_sum,
            "gold_monthly_income_sum_usd": float(gold_monthly_sum),
            "silver_annual_income_sum_usd": silver_annual_sum,
            "gold_annual_income_sum_usd": float(gold_annual_sum),
            "leaver_annual_income_sum_usd": leaver_annual_sum,
            "est_replacement_cost_low_0_5x_usd": float(low_sum),
            "est_replacement_cost_mid_1_0x_usd": float(mid_sum),
            "est_replacement_cost_high_1_5x_usd": float(high_sum),
            "all_gates_passed": True,
        },
    }


def generate_data_dictionary(
    db_path: Path = GOLD_DB_PATH,
    out_path: Path = DATA_DICTIONARY_PATH,
) -> Path:
    """Auto-generate docs/data_dictionary.md with an HR/Executive summary and live DuckDB specs."""
    tables = [
        "dim_date",
        "dim_department",
        "dim_job_role",
        "dim_education",
        "dim_employee",
        "fact_employee_attrition",
    ]
    lines: list[str] = [
        "# Từ điển Dữ liệu Nhân sự (Data Dictionary)",
        "",
        f"**Phụ trách:** {AUTHOR_ATTRIBUTION}  ",
        "**Nguồn trích xuất:** Kho dữ liệu chuẩn `data/gold/hr_analytics.duckdb` (`1,470` nhân sự)",
        "",
        "Tài liệu giúp **HRBP và Ban Giám đốc** tra cứu nhanh ý nghĩa các trường thông tin dùng trong báo cáo, kèm bảng cấu trúc kỹ thuật cho đội ngũ BI.",
        "",
        "---",
        "",
        "## 1. Danh mục Trường Dữ liệu Cốt lõi (Dành cho HR & Ban Giám đốc)",
        "",
        "| Nhóm Thông tin | Tên Trường | Ý nghĩa Nghiệp vụ | Giá trị / Đơn vị Chuẩn |",
        "| :--- | :--- | :--- | :--- |",
        "| **Định danh & Trạng thái** | `employee_id` | Mã định danh ẩn danh của nhân viên | Số nguyên duy nhất (`1,470` mã) |",
        "| **Định danh & Trạng thái** | `attrition_flag` | Trạng thái nghỉ việc | `1` = Đã nghỉ việc (`237`), `0` = Đang làm việc (`1,233`) |",
        "| **Tổ chức & Công việc** | `department_name` | Khối / Phòng ban trực thuộc | `Sales`, `Research & Development`, `Human Resources` |",
        "| **Tổ chức & Công việc** | `job_role` | Chức danh công việc hiện tại | `9` chức danh (từ `Sales Rep` đến `Research Director`) |",
        "| **Tổ chức & Công việc** | `job_level` | Cấp bậc vị trí trong tổ chức | Cấp `1` (Entry) đến Cấp `5` (Executive) |",
        "| **Áp lực Vận hành** | `over_time_flag` | Tình trạng làm thêm giờ | `1` = Có làm thêm giờ (`Yes`), `0` = Không (`No`) |",
        "| **Áp lực Vận hành** | `business_travel` | Tần suất đi công tác | `Non-Travel`, `Travel_Rarely`, `Travel_Frequently` |",
        "| **Đãi ngộ (Chuẩn)** | `monthly_income` | Thu nhập cơ bản hàng tháng (chỉ số chuẩn) | USD / tháng (`$1,009 – $19,999`) |",
        "| **Đãi ngộ (Chuẩn)** | `annual_income` | Thu nhập quy đổi theo năm | USD / năm (`monthly_income × 12`) |",
        "| **Đãi ngộ (Chuẩn)** | `stock_option_level` | Mức quyền chọn cổ phiếu gắn kết | Bậc `0` (Không có) đến `3` (Cao nhất) |",
        "| **Đãi ngộ (Chuẩn)** | `est_replacement_cost_*` | Ước tính chi phí thay thế (giả định SHRM/Gallup) | `0.5x` (Thấp), `1.0x` (Chuẩn), `1.5x` (Cao) × `annual_income` |",
        "| **Thâm niên & Phát triển** | `years_at_company` | Tổng số năm làm việc tại công ty | Số năm (`0 – 40` năm; chia nhóm `0-1`, `2-4`, `5-9`, `10+`) |",
        "| **Thâm niên & Phát triển** | `years_since_last_promotion` | Số năm kể từ lần thăng chức gần nhất | Số năm (`0 – 15` năm) |",
        "| **Thâm niên & Phát triển** | `years_with_curr_manager` | Số năm gắn bó với quản lý trực tiếp hiện tại | Số năm (`0 – 17` năm) |",
        "| **Khảo sát Gắn kết** | `job_satisfaction` / `environment_satisfaction` / `work_life_balance` | Điểm khảo sát hài lòng công việc, môi trường & cân bằng cuộc sống | Thang điểm `1` (Thấp) đến `4` (Rất cao) |",
        "",
        "---",
        "",
        "## 2. Chi tiết Kỹ thuật Bảng Kho Dữ liệu (Dành cho Data / Power BI)",
        "",
        "> Toàn bộ bảng dữ liệu liên kết và đo lường trong `fact_employee_attrition` đều có **0.00% giá trị trống** (`sk = -1` được dùng làm dòng dự phòng Unknown trong các bảng Dimension).",
        "",
        "<details>",
        "<summary>Mở rộng bảng schema đầy đủ tự động trích xuất từ DuckDB</summary>",
        "",
    ]

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        for tbl in tables:
            row_cnt = int(con.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])
            schema_rows = con.execute(f"DESCRIBE {tbl};").fetchall()
            lines.append(f"### `{tbl}` ({row_cnt:,} rows)")
            lines.append("")
            lines.append("| Table | Column | Type | Null % | Definition | SCD Type |")
            lines.append("| :--- | :--- | :--- | ---: | :--- | :--- |")
            for col_info in schema_rows:
                col_name = str(col_info[0])
                col_type = str(col_info[1])
                null_cnt = int(
                    con.execute(f"SELECT COUNT(*) - COUNT({col_name}) FROM {tbl};").fetchone()[0]
                )
                null_pct = (null_cnt / row_cnt * 100.0) if row_cnt > 0 else 0.0
                definition, scd_type = COLUMN_DEFINITIONS.get(
                    (tbl, col_name),
                    ("Gold star schema column.", "Standard"),
                )
                lines.append(
                    f"| `{tbl}` | `{col_name}` | `{col_type}` | {null_pct:.2f}% | {definition} | {scd_type} |"
                )
            lines.append("")
    finally:
        con.close()

    lines.append("</details>")
    lines.append("")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def run_pipeline() -> dict[str, Any]:
    """Execute full Bronze -> Silver -> Gold Medallion pipeline and emit audit artifacts."""
    df_bronze, bronze_meta = build_bronze()
    df_silver, silver_meta = build_silver(df_bronze)
    gold_meta = build_gold(df_silver)
    dict_path = generate_data_dictionary()

    audit_payload: dict[str, Any] = {
        "author": AUTHOR_ATTRIBUTION,
        "pipeline_run_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bronze": bronze_meta,
        "silver": silver_meta,
        "gold": gold_meta,
        "data_dictionary_path": str(dict_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
    }

    AUDIT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_JSON_PATH.write_text(json.dumps(audit_payload, indent=2), encoding="utf-8")
    return audit_payload


def main() -> None:
    """CLI entrypoint for `python -m hr_analytics.pipeline`."""
    audit = run_pipeline()
    rec = audit["gold"]["quality_gates"]["reconciliation"]
    print(
        f"Pipeline complete | Bronze={audit['bronze']['row_count']} "
        f"| Silver={audit['silver']['row_count']} "
        f"| Gold Fact={rec['gold_fact_rows']} "
        f"| Attritions={rec['gold_attritions']} ({rec['attrition_rate_pct']}%) "
        f"| MonthlyIncome=${rec['gold_monthly_income_sum_usd']:,.0f}"
    )


if __name__ == "__main__":
    main()
