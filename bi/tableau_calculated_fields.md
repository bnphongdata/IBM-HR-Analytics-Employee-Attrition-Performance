# Tableau Calculated Fields & Semantic Layer Specification

**Author:** Bùi Nhất Phong (`bnphongdata`)  
**Target Data Source:** Gold Kimball Star Schema (`data/gold/hr_analytics.duckdb` / `data/gold/*.parquet`)  
**Fact Table:** `fact_employee_attrition` (Grain: 1 row = 1 employee snapshot)  
**Dimension Tables:** `dim_date`, `dim_department`, `dim_job_role`, `dim_education`, `dim_employee`

---

## 1. BI Semantic Modeling Rules (Tableau Data Source)

1. **Relationships (Noodle / Logical Layer):** Connect each dimension table (`dim_date` on `date_sk = snapshot_date_sk`, `dim_department`, `dim_job_role`, `dim_education`, `dim_employee`) to `fact_employee_attrition` using **Many-to-One** cardinality on the surrogate keys (`*_sk`), with Referential Integrity set to *"Some records match"* (dimensions contain explicit `sk = -1` Unknown rows).
2. **Date Handling:** Disable Tableau automatic date hierarchy generation where explicit `dim_date` calendar attributes (`year`, `quarter`, `month_name`, `full_date`) are used.
3. **Zero-Safe Division:** Wrap every denominator in `ZN(...)` / `IIF(SUM(...) = 0, 0, ...)` to prevent `NULL` propagation on filtered views.
4. **Row-Level Security (RLS):** Enforce User Filters on `dim_department[department_name]` and `dim_job_role[job_role]` (e.g., `USERNAME() = [rls_principal]` or `ISMEMBEROF(...)`) so filters flow cleanly to `fact_employee_attrition`.

---

## 2. Core Headcount & Attrition Measures

### `[Headcount]`
```tableau
COUNT([fact_employee_attrition])
```

### `[Leavers]`
```tableau
SUM([attrition_flag])
```

### `[Active Headcount]`
```tableau
[Headcount] - [Leavers]
```

### `[Attrition Rate %]`
```tableau
IF [Headcount] = 0 THEN 0
ELSE [Leavers] / [Headcount]
END
```

### `[Retention Rate %]`
```tableau
1 - [Attrition Rate %]
```

### `[Company Baseline Attrition Rate %]` *(LOD Expression)*
```tableau
{ FIXED : SUM([attrition_flag]) / COUNT([fact_employee_attrition]) }
```

### `[Attrition Variance vs Baseline (pp)]`
```tableau
[Attrition Rate %] - ATTR([Company Baseline Attrition Rate %])
```

---

## 3. Compensation & Pay Equity Measures

> **Canonical Pay Rule:** Always use `monthly_income` / `annual_income`. Do **not** aggregate `daily_rate`, `hourly_rate`, or `monthly_rate` as payroll measures (synthetic non-reconciled attributes).

### `[Avg Monthly Income (USD)]`
```tableau
AVG([monthly_income])
```

### `[Median Monthly Income (USD)]`
```tableau
MEDIAN([monthly_income])
```

### `[Total Annualized Payroll (USD)]`
```tableau
SUM([annual_income])
```

### `[Leaver Median Monthly Income (USD)]`
```tableau
MEDIAN(IF [attrition_flag] = 1 THEN [monthly_income] ELSE NULL END)
```

### `[Active Median Monthly Income (USD)]`
```tableau
MEDIAN(IF [attrition_flag] = 0 THEN [monthly_income] ELSE NULL END)
```

### `[Leaver vs Active Median Pay Gap (USD)]`
```tableau
[Leaver Median Monthly Income (USD)] - [Active Median Monthly Income (USD)]
```

---

## 4. Benchmark Replacement Cost Exposure (Scenario Modeling)

> **Important Disclosure:** Replacement costs use SHRM/Gallup benchmark multipliers (`0.5x`, `1.0x`, `1.5x` annual salary). They represent modeled financial exposure scenarios, **not** observed accounting ledger costs.

### Parameter: `[p_Replacement_Multiplier]`
- **Data Type:** Float
- **Current Value:** `1.0`
- **Allowable Values:** Range `0.50` to `1.50`, Step Size `0.05`

### `[Est. Replacement Cost Low (0.5x USD)]`
```tableau
SUM(IF [attrition_flag] = 1 THEN [est_replacement_cost_low_usd] ELSE 0 END)
```

### `[Est. Replacement Cost Mid (1.0x USD)]`
```tableau
SUM(IF [attrition_flag] = 1 THEN [est_replacement_cost_mid_usd] ELSE 0 END)
```

### `[Est. Replacement Cost High (1.5x USD)]`
```tableau
SUM(IF [attrition_flag] = 1 THEN [est_replacement_cost_high_usd] ELSE 0 END)
```

### `[Est. Replacement Cost Scenario (USD)]`
```tableau
SUM(IF [attrition_flag] = 1 THEN [annual_income] * [p_Replacement_Multiplier] ELSE 0 END)
```

### `[Est. Replacement Cost per Leaver Mid (USD)]`
```tableau
IF [Leavers] = 0 THEN 0
ELSE [Est. Replacement Cost Mid (1.0x USD)] / [Leavers]
END
```

---

## 5. OverTime, Early-Tenure (<2y) & Statistical Uncertainty Fields

### `[OverTime Share %]`
```tableau
IF [Headcount] = 0 THEN 0
ELSE SUM([over_time_flag]) / [Headcount]
END
```

### `[OverTime Attrition Rate %]`
```tableau
IF SUM([over_time_flag]) = 0 THEN 0
ELSE SUM(IF [over_time_flag] = 1 THEN [attrition_flag] ELSE 0 END) / SUM([over_time_flag])
END
```

### `[Non-OverTime Attrition Rate %]`
```tableau
IF SUM(IF [over_time_flag] = 0 THEN 1 ELSE 0 END) = 0 THEN 0
ELSE SUM(IF [over_time_flag] = 0 THEN [attrition_flag] ELSE 0 END)
   / SUM(IF [over_time_flag] = 0 THEN 1 ELSE 0 END)
END
```

### `[OverTime Risk Spread (pp)]`
```tableau
[OverTime Attrition Rate %] - [Non-OverTime Attrition Rate %]
```

### `[Early-Tenure (<2y) Headcount]`
```tableau
SUM(IF [years_at_company] < 2 THEN 1 ELSE 0 END)
```

### `[Early-Tenure (<2y) Attrition Risk %]`
```tableau
IF [Early-Tenure (<2y) Headcount] = 0 THEN 0
ELSE SUM(IF [years_at_company] < 2 AND [attrition_flag] = 1 THEN 1 ELSE 0 END)
   / [Early-Tenure (<2y) Headcount]
END
```

### `[Wilson 95% CI Lower]` *(95% Wilson Score Interval, z = 1.96)*
```tableau
IF [Headcount] = 0 THEN 0
ELSE
    (
        ([Attrition Rate %] + (1.96^2) / (2 * [Headcount]))
        - 1.96 * SQRT(
            ([Attrition Rate %] * (1 - [Attrition Rate %]) + (1.96^2) / (4 * [Headcount]))
            / [Headcount]
        )
    ) / (1 + (1.96^2) / [Headcount])
END
```

### `[Wilson 95% CI Upper]` *(95% Wilson Score Interval, z = 1.96)*
```tableau
IF [Headcount] = 0 THEN 0
ELSE
    MIN(1, (
        ([Attrition Rate %] + (1.96^2) / (2 * [Headcount]))
        + 1.96 * SQRT(
            ([Attrition Rate %] * (1 - [Attrition Rate %]) + (1.96^2) / (4 * [Headcount]))
            / [Headcount]
        )
    ) / (1 + (1.96^2) / [Headcount]))
END
```

---

## 6. YoY & Target Benchmark Variance Templates

### Parameter: `[p_Target_Attrition_Cap]`
- **Data Type:** Float (Percentage)
- **Current Value:** `0.12` (12.0% executive SLA target)

### `[Attrition Variance vs Target (pp)]`
```tableau
[Attrition Rate %] - [p_Target_Attrition_Cap]
```

### `[Attrition Rate YoY Change (pp)]` *(For Multi-Period HRIS Snapshots)*
```tableau
[Attrition Rate %] - LOOKUP([Attrition Rate %], -1)
```

### `[Sample Size Guardrail]`
```tableau
IF [Headcount] >= 30 THEN "Sufficient (n >= 30)" ELSE "Low Sample Warning (n < 30)" END
```
