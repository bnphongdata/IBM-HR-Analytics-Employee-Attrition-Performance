# IBM HR Analytics: Employee Attrition & Performance — Medallion Star Schema, Statistical & Causal Inference, BI Semantic Layer (DuckDB, Polars, Lifelines, Streamlit)

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/Warehouse-DuckDB%20Star%20Schema-FFF000?logo=duckdb&logoColor=black)](https://duckdb.org/)
[![Polars](https://img.shields.io/badge/ETL-Polars%20%2B%20Parquet-CD792C)](https://pola.rs/)
[![Streamlit](https://img.shields.io/badge/BI-Streamlit%20%2B%20DAX%20%2B%20Tableau-FF4B4B?logo=streamlit&logoColor=white)](app/dashboard.py)
[![Ruff](https://img.shields.io/badge/Lint-Ruff%20Passing-D7FF64?logo=ruff&logoColor=black)](pyproject.toml)
[![Pytest](https://img.shields.io/badge/Tests-5%2F5%20Passed-2EA44F?logo=pytest&logoColor=white)](tests/test_pipeline.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Author](https://img.shields.io/badge/Author-B%C3%B9i%20Nh%E1%BA%A5t%20Phong%20(bnphongdata)-1B365D)](https://github.com/bnphongdata)

> **TL;DR:** End-to-end HR attrition analytics and executive decision system analyzing **1,470 IBM employee records** (**237 leavers / 16.12% attrition**, **$114.71M annualized payroll**). Built with a **Bronze → Silver → Gold Kimball Star Schema** in **Polars + DuckDB**, **Benjamini-Hochberg FDR** non-parametric inference, **Kitagawa Mix-Shift confounding decomposition**, **Kaplan-Meier tenure survival**, **VIF-clean HC3 Logistic Regression (5-fold CV ROC-AUC = 0.8308)**, **Power BI DAX & Tableau semantic packs**, a **Streamlit dashboard**, and **bilingual (EN & VI) CEO/CFO DOCX reports** by **Bùi Nhất Phong (`bnphongdata`)**.

---

## Table of Contents

- [Executive Summary & Key Metrics](#executive-summary--key-metrics)
- [Architecture & Kimball Star Schema](#architecture--kimball-star-schema)
- [Data Quality, Forensic Audits & Lineage](#data-quality-forensic-audits--lineage)
- [Key Analytical Findings](#key-analytical-findings)
- [Visual Analytics Gallery](#visual-analytics-gallery)
- [Deliverables & BI Semantic Layer](#deliverables--bi-semantic-layer)
- [Repository Structure](#repository-structure)
- [Quickstart & Reproduction](#quickstart--reproduction)
- [Citation, Author & License](#citation-author--license)

---

## Executive Summary & Key Metrics

| KPI / Metric | Verified Value | Scope & Business Meaning |
| :--- | ---: | :--- |
| **Total Workforce Headcount** | **1,470** | `1,233` Active (`83.88%`) + `237` Leavers (`16.12%`) across 3 departments & 9 roles |
| **Total Monthly Payroll (`monthly_income`)** | **$9,559,309** | Canonical monthly payroll (`$114,711,708` annualized across 1,470 records) |
| **Leaver Annualized Payroll** | **$13,614,492** | Annualized salary base of the 237 departed employees (`$1,134,541/month`) |
| **Benchmark Replacement Exposure (0.5x / 1.0x / 1.5x)** | **$6.81M / $13.61M / $20.42M** | SHRM/Gallup assumed turnover cost scenarios (*not observed accounting ledger spend*) |
| **Top Risk Multiplier: `OverTime = Yes`** | **30.53%** vs. **10.44%** | `2.92x` relative risk (`+20.09 pp`, Cramér's `V = 0.244`, `q = 2.28e-19`, Logit `OR = 6.17`) |
| **Highest-Rate Role: `Sales Representative`** | **39.76%** (`33/83`) | 95% Wilson CI `[29.91%, 50.52%]`; `Sales Executive` leads cost exposure at **$5.12M** (1.0x) |
| **Compounding Hotspots (`n >= 69`)** | **55.07%** & **52.56%** | `OverTime=Yes` + `0–1y Tenure` (`38/69`) and `OverTime=Yes` + `JobLevel=1` (`82/156`) |
| **Median Monthly Pay Gap (Leavers vs. Active)** | **-$2,002 / mo** | Leaver median **$3,202** (`IQR $3,543`) vs. Active **$5,204** (`IQR $5,623`, Cliff's `δ = -0.311`) |
| **5-Year Snapshot Survival (`OverTime`)** | **75.88%** vs. **92.01%** | `16.13 pp` 5-year survival gap (Log-Rank `χ² = 81.71`, `p = 1.58e-19`) |
| **VIF-Clean Logistic Model (5-Fold CV)** | **ROC-AUC = 0.8308** | `PR-AUC = 0.6127`, `Brier = 0.0951`; `max VIF = 4.69` after pruning `job_level` (`VIF = 11.65`) |

---

## Architecture & Kimball Star Schema

### Medallion Flow

```mermaid
flowchart LR
    RAW["Raw CSV<br/>WA_Fn-UseC_-HR-Employee-Attrition.csv<br/>1,470 rows x 35 cols"]
    BRZ["Bronze Parquet<br/>_ingested_at, _source_file,<br/>_batch_id, _row_hash (SHA-256)"]
    SLV["Silver Parquet<br/>snake_case, bands, zero-variance &<br/>synthetic rate trap audits"]
    GLD["Gold Star Schema (DuckDB + Parquet)<br/>5 Dimensions (with sk=-1) + 1 Fact"]
    ANL["Statistical & Causal Engine<br/>FDR, Kitagawa, KM Survival, VIF Logit"]
    OUT["Delivery Layer<br/>6 Charts (200 DPI), DAX/Tableau,<br/>Streamlit, EN & VI CEO DOCX"]

    RAW --> BRZ --> SLV --> GLD --> ANL --> OUT
```

### Gold Star Schema (`data/gold/hr_analytics.duckdb`)

```mermaid
erDiagram
    dim_date ||--o{ fact_employee_attrition : "snapshot_date_sk"
    dim_employee ||--o{ fact_employee_attrition : "employee_sk"
    dim_department ||--o{ fact_employee_attrition : "department_sk"
    dim_job_role ||--o{ fact_employee_attrition : "job_role_sk"
    dim_education ||--o{ fact_employee_attrition : "education_sk"

    dim_date {
        INTEGER date_sk PK
        DATE full_date
        INTEGER year
        INTEGER quarter
        BOOLEAN is_snapshot_date
    }

    dim_department {
        INTEGER department_sk PK
        VARCHAR department_name
        VARCHAR department_code
        VARCHAR scd_type
    }

    dim_job_role {
        INTEGER job_role_sk PK
        VARCHAR job_role
        VARCHAR role_family
        DATE effective_from
        DATE effective_to
        BOOLEAN is_current
    }

    dim_education {
        INTEGER education_sk PK
        INTEGER education_level
        VARCHAR education_label
        VARCHAR education_field
        BOOLEAN is_stem_field
    }

    dim_employee {
        INTEGER employee_sk PK
        INTEGER employee_id
        INTEGER age
        VARCHAR age_band
        VARCHAR gender
        VARCHAR marital_status
        INTEGER job_level
        INTEGER prior_job_level
        VARCHAR tenure_band
        VARCHAR income_band
    }

    fact_employee_attrition {
        INTEGER attrition_fact_sk PK
        INTEGER snapshot_date_sk FK
        INTEGER employee_sk FK
        INTEGER department_sk FK
        INTEGER job_role_sk FK
        INTEGER education_sk FK
        INTEGER employee_id
        INTEGER attrition_flag
        INTEGER over_time_flag
        DOUBLE monthly_income
        DOUBLE annual_income
        DOUBLE est_replacement_cost_low_usd
        DOUBLE est_replacement_cost_mid_usd
        DOUBLE est_replacement_cost_high_usd
    }
```

### Tech Stack Rationale

| Layer | Technology | Why It Was Chosen |
| :--- | :--- | :--- |
| **ETL & Warehouse** | **Polars + DuckDB + ZSTD Parquet** | Right-sized for single-file HR tabular scale (`1,470` rows) with strict SQL DDL, surrogate keys, and zero JVM overhead |
| **Statistics & Causal** | **SciPy, Statsmodels, Lifelines, Scikit-learn** | Non-parametric rank tests (`Cliff's δ`), BH-FDR, HC3 robust SEs, VIF diagnostics, KM survival, and stratified CV |
| **BI & Visualization** | **Matplotlib/Seaborn, Power BI DAX, Tableau, Streamlit** | Publication-grade 200-DPI static charts + portable semantic measures + interactive local executive explorer |
| **Reporting & QA** | **python-docx, Ruff, Pytest, GitHub Actions** | Automated bilingual EN/VI board packs, strict linting, data-reconciliation unit tests, and CI reproducibility |

---

## Data Quality, Forensic Audits & Lineage

Full governance specs live in [docs/kpi_framework.md](docs/kpi_framework.md), [docs/data_lineage_and_cleaning.md](docs/data_lineage_and_cleaning.md), [docs/data_dictionary.md](docs/data_dictionary.md), and [reports/outputs/data_quality_audit.json](reports/outputs/data_quality_audit.json).

1. **Zero-Variance Columns Detected:** `EmployeeCount` (`1`), `Over18` (`"Y"`), and `StandardHours` (`80`) have `n_unique = 1`. Retained in Silver for auditability and excluded from Gold modeling.
2. **Synthetic Rate Inconsistency Trap Resolved:** `MonthlyIncome` exhibits strong structural validity with `JobLevel` (`r = 0.9503`) and `TotalWorkingYears` (`r = 0.7729`), whereas `DailyRate` (`r = 0.0077`), `HourlyRate` (`r = -0.0158`), and `MonthlyRate` (`r = 0.0348`) are uncorrelated synthetic attributes (`DailyRate × 21.67` exceeds `MonthlyIncome` by `3.03x` at median). **`monthly_income` / `annual_income` is enforced as the canonical pay measure.**
3. **PII & Integrity Gates:** Regex and column-name scans confirm **0 direct PII columns** (`employee_id` is pseudonymous). All **6/6** Gold tables pass PK uniqueness (`COUNT(*) == COUNT(DISTINCT *_sk)`), **`sk = -1` Unknown sentinel row presence**, **0 NULL/orphan FKs**, and exact financial reconciliation (`$9,559,309` monthly / `$114,711,708` annual).

---

## Key Analytical Findings

1. **Overtime Is the #1 Operational Attrition Correlate:** Employees working overtime (`n = 416`) exit at **30.53%** (95% Wilson CI `[26.30%, 35.12%]`) versus **10.44%** (`[8.73%, 12.43%]`) for non-overtime peers (`n = 1,054`) — a **+20.09 pp** gap (`V = 0.244`, `q = 2.28e-19`). In the VIF-clean multivariate model, `OverTime = Yes` retains an adjusted **Odds Ratio of 6.17** (95% CI `[4.26, 8.94]`, `p < 0.001`).
2. **Pay & Early-Tenure Vulnerability (Skew-Safe Forensics):** `MonthlyIncome` is strongly right-skewed (`skewness = 1.37`, `Gini = 0.374`). Leavers earn a median **$3,202/mo** (`IQR $3,543`, 5% winsorized mean `$4,606`) vs. **$5,204/mo** (`IQR $5,623`, 5% winsorized mean `$6,793`) for active staff — a **-$2,002/mo** median gap (`Cliff's δ = -0.311`, `q = 1.38e-13`). Half of all leavers exit by **3.0 years** (`IQR 6.0y`) vs. **6.0 years** (`IQR 7.0y`) for active staff (`Cliff's δ = -0.298`, `q = 1.17e-12`).
3. **Kitagawa Mix-Shift Exposes Confounding Suppression in Sales vs. R&D:** Aggregate Sales attrition (**20.63%**) exceeds R&D (**13.84%**) by **+6.79 pp**. Stratifying by `JobLevel` reveals **no Simpson's reversal**, but strong **confounding suppression**: R&D employs **45.2%** Level-1 staff vs. **17.0%** in Sales (`mix-shift = -6.05 pp`), masking nearly half of Sales' true within-level **Pure Rate Effect of +12.84 pp**. Meanwhile, the `OverTime` gap (`+20.09 pp`) is **99.3% pure rate (`+19.96 pp`)**.
4. **Risk Concentration vs. Dollar Exposure (`JobRole`):** `Sales Representative` records the highest attrition rate at **39.76%** (`33/83`, `$0.94M` 1.0x exposure), followed by `Laboratory Technician` (**23.94%**, `62/259`, `$2.17M`) and `Human Resources` (**23.08%**, `12/52`, `$0.54M`). However, **`Sales Executive`** drives the single largest modeled replacement-cost exposure at **$5.12M** (`57/326 = 17.48%`, 37.6% of total leaver payroll exposure).
5. **Compounding Hotspots & Pilot Sizing:** When `OverTime = Yes` compounds with `0–1y Tenure` (`n = 69`) or `JobLevel = 1` (`n = 156`), attrition exceeds 50% (**55.07%** and **52.56%**). Because `OverTime=Yes & JobLevel=1` (`n = 156`) is underpowered for a 15% holdout (`MDE = 30.0 pp`), a **50/50 or stepped-wedge pilot** across all `OverTime = Yes` staff (`n = 416`, `α = 0.05`, `Power = 80%`) is powered to detect a **-11.8 pp** reduction (a 40% relative drop requires `n = 384`).
6. **Non-Significant Factors (Discipline Check):** `Gender` (`17.01%` Male vs. `14.80%` Female, `q = 0.325`), `PercentSalaryHike` (`q = 0.785`), `PerformanceRating` (`q = 0.946`), `HourlyRate` (`q = 0.798`), and `MonthlyRate` (`q = 0.579`) show no statistically significant univariate association after BH-FDR correction. *(All findings are observational associations; causality requires an RCT or DiD pilot.)*

---

## Visual Analytics Gallery

| Driver Forest Plot (95% Wilson CIs) | Role Risk vs. Benchmark Replacement Exposure |
| :---: | :---: |
| ![Attrition driver forest plot showing 95% Wilson Score confidence intervals across OverTime, JobLevel, MaritalStatus, BusinessTravel, and StockOptionLevel](reports/figures/01_attrition_driver_forest_wilson_ci.png) | ![Two-panel chart showing Job Role attrition rate vs median monthly income quadrant and modeled 1.0x replacement cost exposure led by Sales Executive at $5.12M](reports/figures/02_job_role_risk_vs_replacement_cost.png) |
| **Income & Tenure Distribution Forensics** | **Kaplan-Meier Tenure Survival by OverTime** |
| ![Kernel density distribution plots comparing MonthlyIncome and YearsAtCompany for leavers versus active employees with medians, winsorized means, and Cliff's Delta](reports/figures/03_income_tenure_distribution_forensics.png) | ![Kaplan-Meier survival curves comparing OverTime Yes vs No showing 5-year retention dropping from 92.0% to 75.9% with Greenwood 95% CI bands and risk table](reports/figures/04_kaplan_meier_tenure_survival.png) |
| **Kitagawa Mix-Shift & VIF-Clean Logit Odds Ratios** | **OverTime x JobLevel / Tenure Interaction Heatmaps** |
| ![Kitagawa mix-shift decomposition of Sales vs R&D and OverTime paired with VIF-clean multivariate logistic regression HC3 odds ratios](reports/figures/05_kitagawa_mix_shift_and_multivariate_odds.png) | ![Interaction heatmaps across OverTime by JobLevel and Tenure Band highlighting 52.6% attrition at L1+OverTime and 55.1% at 0-1y tenure+OverTime](reports/figures/06_interaction_heatmap_overtime_role_tenure.png) |

---

## Deliverables & BI Semantic Layer

- **Executive DOCX Reports (Bilingual, CFO-Reconciled):**
  - English CEO / CHRO / CFO Report: [reports/IBM_HR_Attrition_Executive_Report_EN.docx](reports/IBM_HR_Attrition_Executive_Report_EN.docx)
  - Vietnamese CEO / Board Report: [reports/IBM_HR_Attrition_Executive_Report_CEO.docx](reports/IBM_HR_Attrition_Executive_Report_CEO.docx)
- **BI Semantic Layer:**
  - Power BI Project (`.pbip` + TMDL + 3-Page PBIR): [bi/powerbi_project/IBM_HR_Attrition_Executive.pbip](bi/powerbi_project/IBM_HR_Attrition_Executive.pbip) *(open directly in Power BI Desktop — pre-wired with portable Gold CSVs & `ExecutiveTheme.json`)*
  - Power BI DAX Measures: [bi/powerbi_dax_measures.dax](bi/powerbi_dax_measures.dax) (Auto Date/Time OFF, `DIVIDE(..., 0)` everywhere, 1:M single-direction, RLS-ready)
  - Tableau Calculated Fields & LODs: [bi/tableau_calculated_fields.md](bi/tableau_calculated_fields.md)
  - Interactive Streamlit + Plotly App: [app/dashboard.py](app/dashboard.py)
- **Structured Outputs & Governance:**
  - Data Quality Audit JSON: [reports/outputs/data_quality_audit.json](reports/outputs/data_quality_audit.json)
  - Statistical Summary JSON: [reports/outputs/statistical_summary.json](reports/outputs/statistical_summary.json)
  - KPI Framework & Data Dictionary: [docs/kpi_framework.md](docs/kpi_framework.md) | [docs/data_dictionary.md](docs/data_dictionary.md)

<details>
<summary>Inspect Sample Power BI DAX Measures & Multivariate Model Summary</summary>

```dax
Attrition Rate % =
DIVIDE([Attrition Leavers], [Total Headcount], 0)

Est Replacement Cost (Mid 1.0x USD) =
CALCULATE(
    SUM(fact_employee_attrition[est_replacement_cost_mid_usd]),
    fact_employee_attrition[attrition_flag] = 1
)

Early Tenure (<2y) Attrition Rate % =
DIVIDE(
    CALCULATE([Attrition Leavers], dim_employee[tenure_band] = "0-1 yrs"),
    CALCULATE([Total Headcount], dim_employee[tenure_band] = "0-1 yrs"),
    0
)
```

- **VIF-Clean Logistic Regression (`statsmodels` HC3 + 5-Fold Stratified CV):**
  - Dropped `job_level` (`VIF = 11.65`) → 22 features with `max VIF = 4.69`
  - McFadden Pseudo-$R^2$ = `0.2964`, 5-Fold CV `ROC-AUC = 0.8308` (`SD = 0.0180`), `PR-AUC = 0.6127`, `Brier = 0.0951`
  - Top positive ORs: `over_time_flag` (`OR = 6.17 [4.26, 8.94]`), `is_travel_frequently` (`2.62 [1.79, 3.84]`), `is_single` (`2.22 [1.38, 3.58]`), `is_sales_dept` (`2.02 [1.43, 2.86]`)

</details>

---

## Repository Structure

```text
├── .github/workflows/ci.yml              # GitHub Actions CI (ruff + full pipeline + pytest)
├── app/dashboard.py                      # Interactive Streamlit + Plotly HR analytics app
├── bi/
│   ├── powerbi_dax_measures.dax          # Power BI semantic measures & Wilson CI templates
│   └── tableau_calculated_fields.md      # Tableau LODs & calculated field recipes
├── docs/
│   ├── data_dictionary.md                # Auto-generated Gold Star Schema dictionary
│   ├── data_lineage_and_cleaning.md      # Medallion rules, SCD 1/2/3 rationale, DQ gates
│   └── kpi_framework.md                  # Driver tree & Single Source of Truth definitions
├── reports/
│   ├── figures/                          # 6 inspected 200-DPI PNG charts
│   ├── outputs/                          # data_quality_audit.json & statistical_summary.json
│   ├── IBM_HR_Attrition_Executive_Report_EN.docx
│   └── IBM_HR_Attrition_Executive_Report_CEO.docx
├── src/hr_analytics/
│   ├── __init__.py                       # Package metadata & author attribution
│   ├── pipeline.py                       # Bronze -> Silver -> Gold DuckDB Star Schema ETL
│   ├── stats_helpers.py                  # Robust stats, Cliff's delta, Wilson, FDR, Kitagawa
│   ├── statistical_analysis.py           # Hypothesis tests, KM survival, VIF Logit, Clustering, MDE
│   ├── charts.py                         # 6 publication-grade 200-DPI Matplotlib/Seaborn figures
│   ├── report_docx.py                    # Bilingual EN & VI CEO/CFO DOCX generator
│   └── run_all.py                        # End-to-end orchestrator
├── tests/test_pipeline.py                # Reconciliation, Star Schema & deliverable QA tests
├── WA_Fn-UseC_-HR-Employee-Attrition.csv # Source IBM HR Attrition dataset (1,470 rows)
├── pyproject.toml                        # uv/hatchling project & Ruff/Pytest configuration
└── LICENSE                               # MIT License
```

---

## Quickstart & Reproduction

```bash
# 1. Install Python 3.12 dependencies with uv
uv sync --python 3.12

# 2. Run the full end-to-end pipeline (ETL -> Stats -> Charts -> Bilingual DOCX)
uv run python -m hr_analytics.run_all

# 3. Launch the interactive Streamlit + Plotly dashboard
uv run streamlit run app/dashboard.py

# 4. Run linting and automated QA tests
uv run ruff check .
uv run pytest -v
```

*(Note: Intermediate Bronze/Silver Parquet and Gold DuckDB binaries under `data/` are gitignored and regenerated deterministically from `WA_Fn-UseC_-HR-Employee-Attrition.csv` via `run_all`.)*

---

## Citation, Author & License

- **Author:** **Bùi Nhất Phong** ([@bnphongdata](https://github.com/bnphongdata))
- **Dataset Citation:** IBM HR Analytics Employee Attrition & Performance (`WA_Fn-UseC_-HR-Employee-Attrition.csv`), synthetic benchmark dataset originally published by IBM Watson Analytics.
- **License:** Distributed under the [MIT License](LICENSE).
