# Từ điển Dữ liệu Nhân sự (Data Dictionary)

**Phụ trách:** Bùi Nhất Phong (bnphongdata)  
**Nguồn trích xuất:** Kho dữ liệu chuẩn `data/gold/hr_analytics.duckdb` (`1,470` nhân sự)

Tài liệu giúp **HRBP và Ban Giám đốc** tra cứu nhanh ý nghĩa các trường thông tin dùng trong báo cáo, kèm bảng cấu trúc kỹ thuật cho đội ngũ BI.

---

## 1. Danh mục Trường Dữ liệu Cốt lõi (Dành cho HR & Ban Giám đốc)

| Nhóm Thông tin | Tên Trường | Ý nghĩa Nghiệp vụ | Giá trị / Đơn vị Chuẩn |
| :--- | :--- | :--- | :--- |
| **Định danh & Trạng thái** | `employee_id` | Mã định danh ẩn danh của nhân viên | Số nguyên duy nhất (`1,470` mã) |
| **Định danh & Trạng thái** | `attrition_flag` | Trạng thái nghỉ việc | `1` = Đã nghỉ việc (`237`), `0` = Đang làm việc (`1,233`) |
| **Tổ chức & Công việc** | `department_name` | Khối / Phòng ban trực thuộc | `Sales`, `Research & Development`, `Human Resources` |
| **Tổ chức & Công việc** | `job_role` | Chức danh công việc hiện tại | `9` chức danh (từ `Sales Rep` đến `Research Director`) |
| **Tổ chức & Công việc** | `job_level` | Cấp bậc vị trí trong tổ chức | Cấp `1` (Entry) đến Cấp `5` (Executive) |
| **Áp lực Vận hành** | `over_time_flag` | Tình trạng làm thêm giờ | `1` = Có làm thêm giờ (`Yes`), `0` = Không (`No`) |
| **Áp lực Vận hành** | `business_travel` | Tần suất đi công tác | `Non-Travel`, `Travel_Rarely`, `Travel_Frequently` |
| **Đãi ngộ (Chuẩn)** | `monthly_income` | Thu nhập cơ bản hàng tháng (chỉ số chuẩn) | USD / tháng (`$1,009 – $19,999`) |
| **Đãi ngộ (Chuẩn)** | `annual_income` | Thu nhập quy đổi theo năm | USD / năm (`monthly_income × 12`) |
| **Đãi ngộ (Chuẩn)** | `stock_option_level` | Mức quyền chọn cổ phiếu gắn kết | Bậc `0` (Không có) đến `3` (Cao nhất) |
| **Đãi ngộ (Chuẩn)** | `est_replacement_cost_*` | Ước tính chi phí thay thế (giả định SHRM/Gallup) | `0.5x` (Thấp), `1.0x` (Chuẩn), `1.5x` (Cao) × `annual_income` |
| **Thâm niên & Phát triển** | `years_at_company` | Tổng số năm làm việc tại công ty | Số năm (`0 – 40` năm; chia nhóm `0-1`, `2-4`, `5-9`, `10+`) |
| **Thâm niên & Phát triển** | `years_since_last_promotion` | Số năm kể từ lần thăng chức gần nhất | Số năm (`0 – 15` năm) |
| **Thâm niên & Phát triển** | `years_with_curr_manager` | Số năm gắn bó với quản lý trực tiếp hiện tại | Số năm (`0 – 17` năm) |
| **Khảo sát Gắn kết** | `job_satisfaction` / `environment_satisfaction` / `work_life_balance` | Điểm khảo sát hài lòng công việc, môi trường & cân bằng cuộc sống | Thang điểm `1` (Thấp) đến `4` (Rất cao) |

---

## 2. Chi tiết Kỹ thuật Bảng Kho Dữ liệu (Dành cho Data / Power BI)

> Toàn bộ bảng dữ liệu liên kết và đo lường trong `fact_employee_attrition` đều có **0.00% giá trị trống** (`sk = -1` được dùng làm dòng dự phòng Unknown trong các bảng Dimension).

<details>
<summary>Mở rộng bảng schema đầy đủ tự động trích xuất từ DuckDB</summary>

### `dim_date` (367 rows)

| Table | Column | Type | Null % | Definition | SCD Type |
| :--- | :--- | :--- | ---: | :--- | :--- |
| `dim_date` | `date_sk` | `INTEGER` | 0.00% | Surrogate integer primary key (YYYYMMDD, or -1 for Unknown). | Static Spine |
| `dim_date` | `full_date` | `DATE` | 0.00% | Calendar date (1900-01-01 for Unknown row). | Static Spine |
| `dim_date` | `year` | `INTEGER` | 0.00% | Calendar year number. | Static Spine |
| `dim_date` | `quarter` | `INTEGER` | 0.00% | Calendar quarter number (1-4). | Static Spine |
| `dim_date` | `quarter_name` | `VARCHAR` | 0.00% | Formatted calendar quarter (e.g., Q4-2024). | Static Spine |
| `dim_date` | `month_num` | `INTEGER` | 0.00% | Calendar month number (1-12). | Static Spine |
| `dim_date` | `month_name` | `VARCHAR` | 0.00% | Full English month name. | Static Spine |
| `dim_date` | `day_of_month` | `INTEGER` | 0.00% | Day of month (1-31). | Static Spine |
| `dim_date` | `day_of_week` | `VARCHAR` | 0.00% | Full weekday name. | Static Spine |
| `dim_date` | `is_weekend` | `BOOLEAN` | 0.00% | Boolean flag indicating Saturday or Sunday. | Static Spine |
| `dim_date` | `is_snapshot_date` | `BOOLEAN` | 0.00% | Boolean flag marking the HR workforce snapshot date (2024-12-31). | Static Spine |
| `dim_date` | `fiscal_year` | `INTEGER` | 0.00% | Fiscal year aligned with calendar year. | Static Spine |
| `dim_date` | `fiscal_quarter` | `VARCHAR` | 0.00% | Fiscal quarter label. | Static Spine |

### `dim_department` (4 rows)

| Table | Column | Type | Null % | Definition | SCD Type |
| :--- | :--- | :--- | ---: | :--- | :--- |
| `dim_department` | `department_sk` | `INTEGER` | 0.00% | Surrogate integer primary key (-1 for Unknown). | SCD Type 1 |
| `dim_department` | `department_name` | `VARCHAR` | 0.00% | Standardized IBM HR department name. | SCD Type 1 |
| `dim_department` | `department_code` | `VARCHAR` | 0.00% | Short department code (HR, R&D, SLS, UNK). | SCD Type 1 |
| `dim_department` | `cost_center_category` | `VARCHAR` | 0.00% | Executive cost center grouping. | SCD Type 1 |
| `dim_department` | `scd_type` | `VARCHAR` | 0.00% | Slowly Changing Dimension policy tag. | Metadata |

### `dim_job_role` (10 rows)

| Table | Column | Type | Null % | Definition | SCD Type |
| :--- | :--- | :--- | ---: | :--- | :--- |
| `dim_job_role` | `job_role_sk` | `INTEGER` | 0.00% | Surrogate integer primary key (-1 for Unknown). | SCD Type 2 |
| `dim_job_role` | `job_role` | `VARCHAR` | 0.00% | Standardized job role title. | SCD Type 2 |
| `dim_job_role` | `role_family` | `VARCHAR` | 0.00% | Functional role family grouping. | SCD Type 2 |
| `dim_job_role` | `effective_from` | `DATE` | 0.00% | SCD Type 2 effective start date. | SCD Type 2 Metadata |
| `dim_job_role` | `effective_to` | `DATE` | 0.00% | SCD Type 2 effective end date (9999-12-31 for current). | SCD Type 2 Metadata |
| `dim_job_role` | `is_current` | `BOOLEAN` | 0.00% | Boolean indicating active/current role version. | SCD Type 2 Metadata |
| `dim_job_role` | `scd_type` | `VARCHAR` | 0.00% | Slowly Changing Dimension policy tag. | Metadata |

### `dim_education` (31 rows)

| Table | Column | Type | Null % | Definition | SCD Type |
| :--- | :--- | :--- | ---: | :--- | :--- |
| `dim_education` | `education_sk` | `INTEGER` | 0.00% | Surrogate integer primary key (-1 for Unknown). | SCD Type 1 |
| `dim_education` | `education_level` | `INTEGER` | 0.00% | Ordinal education attainment code (1-5, -1 Unknown). | SCD Type 1 |
| `dim_education` | `education_label` | `VARCHAR` | 0.00% | Human-readable education attainment label. | SCD Type 1 |
| `dim_education` | `education_field` | `VARCHAR` | 0.00% | Academic specialization / field of study. | SCD Type 1 |
| `dim_education` | `is_stem_field` | `BOOLEAN` | 0.00% | Boolean flag for Life Sciences, Medical, or Technical Degree. | SCD Type 1 |
| `dim_education` | `scd_type` | `VARCHAR` | 0.00% | Slowly Changing Dimension policy tag. | Metadata |

### `dim_employee` (1,471 rows)

| Table | Column | Type | Null % | Definition | SCD Type |
| :--- | :--- | :--- | ---: | :--- | :--- |
| `dim_employee` | `employee_sk` | `INTEGER` | 0.00% | Surrogate integer primary key (-1 for Unknown). | Surrogate Key |
| `dim_employee` | `employee_id` | `INTEGER` | 0.00% | Pseudonymous employee identifier mapped from EmployeeNumber. | Natural Key |
| `dim_employee` | `age` | `INTEGER` | 0.07% | Employee age in years at snapshot. | SCD Type 1 |
| `dim_employee` | `age_band` | `VARCHAR` | 0.00% | Standardized age cohort (18-25, 26-35, 36-45, 46-55, 56+). | SCD Type 1 |
| `dim_employee` | `gender` | `VARCHAR` | 0.00% | Self-reported gender category. | SCD Type 1 |
| `dim_employee` | `marital_status` | `VARCHAR` | 0.00% | Marital status (Single, Married, Divorced). | SCD Type 1 |
| `dim_employee` | `business_travel` | `VARCHAR` | 0.00% | Travel frequency band (Non-Travel, Travel_Rarely, Travel_Frequently). | SCD Type 1 / 3 |
| `dim_employee` | `over_time` | `VARCHAR` | 0.00% | Overtime eligibility/status string (Yes/No). | SCD Type 1 / 3 |
| `dim_employee` | `over_time_flag` | `INTEGER` | 0.07% | Binary overtime indicator (1 = Yes, 0 = No). | SCD Type 1 / 3 |
| `dim_employee` | `job_level` | `INTEGER` | 0.07% | Current corporate job level (1-5). | SCD Type 3 |
| `dim_employee` | `prior_job_level` | `INTEGER` | 100.00% | SCD Type 3 placeholder storing prior job level upon promotion (NULL on baseline snapshot). | SCD Type 3 |
| `dim_employee` | `job_level_label` | `VARCHAR` | 0.00% | Descriptive job level label (Entry L1 to Executive L5). | SCD Type 3 |
| `dim_employee` | `stock_option_level` | `INTEGER` | 0.07% | Equity grant tier (0-3). | SCD Type 1 |
| `dim_employee` | `distance_from_home` | `INTEGER` | 0.07% | Commute distance from home in miles/km units. | SCD Type 1 |
| `dim_employee` | `num_companies_worked` | `INTEGER` | 0.07% | Count of prior employers. | SCD Type 1 |
| `dim_employee` | `total_working_years` | `INTEGER` | 0.07% | Total career experience in years. | SCD Type 1 |
| `dim_employee` | `training_times_last_year` | `INTEGER` | 0.07% | Completed training sessions in prior 12 months. | SCD Type 1 |
| `dim_employee` | `years_at_company` | `INTEGER` | 0.07% | Company tenure in years. | SCD Type 1 |
| `dim_employee` | `tenure_band` | `VARCHAR` | 0.00% | Standardized company tenure band (0-1 yrs, 2-4 yrs, 5-9 yrs, 10+ yrs). | SCD Type 1 |
| `dim_employee` | `years_in_current_role` | `INTEGER` | 0.07% | Years spent in current role. | SCD Type 1 |
| `dim_employee` | `years_since_last_promotion` | `INTEGER` | 0.07% | Years elapsed since last promotion. | SCD Type 1 |
| `dim_employee` | `years_with_curr_manager` | `INTEGER` | 0.07% | Years reporting to current manager. | SCD Type 1 |
| `dim_employee` | `income_band` | `VARCHAR` | 0.00% | Canonical monthly income tier (<$3k, $3k-$5,999, $6k-$9,999, $10k+). | SCD Type 1 |
| `dim_employee` | `environment_satisfaction` | `INTEGER` | 0.07% | Survey environment satisfaction score (1-4). | SCD Type 1 |
| `dim_employee` | `job_satisfaction` | `INTEGER` | 0.07% | Survey job satisfaction score (1-4). | SCD Type 1 |
| `dim_employee` | `relationship_satisfaction` | `INTEGER` | 0.07% | Survey relationship satisfaction score (1-4). | SCD Type 1 |
| `dim_employee` | `work_life_balance` | `INTEGER` | 0.07% | Survey work-life balance score (1-4). | SCD Type 1 |
| `dim_employee` | `job_involvement` | `INTEGER` | 0.07% | Survey job involvement score (1-4). | SCD Type 1 |
| `dim_employee` | `performance_rating` | `INTEGER` | 0.07% | Annual performance rating (3-4 in observed dataset). | SCD Type 1 |
| `dim_employee` | `scd_policy_note` | `VARCHAR` | 0.00% | Documentation of SCD Type 1 overwrite vs SCD Type 3 prior-state tracking. | Metadata |

### `fact_employee_attrition` (1,470 rows)

| Table | Column | Type | Null % | Definition | SCD Type |
| :--- | :--- | :--- | ---: | :--- | :--- |
| `fact_employee_attrition` | `attrition_fact_sk` | `INTEGER` | 0.00% | Surrogate integer primary key for fact grain (1 row = 1 employee snapshot). | Fact PK |
| `fact_employee_attrition` | `snapshot_date_sk` | `INTEGER` | 0.00% | Foreign key to dim_date.date_sk (20241231). | Fact FK |
| `fact_employee_attrition` | `employee_sk` | `INTEGER` | 0.00% | Foreign key to dim_employee.employee_sk. | Fact FK |
| `fact_employee_attrition` | `department_sk` | `INTEGER` | 0.00% | Foreign key to dim_department.department_sk. | Fact FK |
| `fact_employee_attrition` | `job_role_sk` | `INTEGER` | 0.00% | Foreign key to dim_job_role.job_role_sk. | Fact FK |
| `fact_employee_attrition` | `education_sk` | `INTEGER` | 0.00% | Foreign key to dim_education.education_sk. | Fact FK |
| `fact_employee_attrition` | `employee_id` | `INTEGER` | 0.00% | Degenerate natural employee identifier for audit reconciliation. | Degenerate Dim |
| `fact_employee_attrition` | `headcount` | `INTEGER` | 0.00% | Additive employee headcount measure (always 1 per snapshot row). | Additive Fact |
| `fact_employee_attrition` | `attrition_flag` | `INTEGER` | 0.00% | Binary attrition indicator (1 = Yes / Leaver, 0 = No / Active). | Additive Fact |
| `fact_employee_attrition` | `over_time_flag` | `INTEGER` | 0.00% | Binary overtime indicator (1 = Yes, 0 = No). | Semi-Additive Flag |
| `fact_employee_attrition` | `job_level` | `INTEGER` | 0.00% | Corporate job level (1-5) at snapshot. | Fact Attribute |
| `fact_employee_attrition` | `age` | `INTEGER` | 0.00% | Employee age in years at snapshot. | Fact Attribute |
| `fact_employee_attrition` | `years_at_company` | `INTEGER` | 0.00% | Company tenure in years at snapshot. | Fact Measure |
| `fact_employee_attrition` | `total_working_years` | `INTEGER` | 0.00% | Total career experience in years. | Fact Measure |
| `fact_employee_attrition` | `distance_from_home` | `INTEGER` | 0.00% | Commute distance in miles/km. | Fact Measure |
| `fact_employee_attrition` | `percent_salary_hike` | `INTEGER` | 0.00% | Most recent salary hike percentage. | Fact Measure |
| `fact_employee_attrition` | `monthly_income` | `DOUBLE` | 0.00% | Canonical monthly base compensation in USD (verified against JobLevel r=0.95). | Additive Fact |
| `fact_employee_attrition` | `annual_income` | `DOUBLE` | 0.00% | Canonical annualized compensation in USD (monthly_income * 12). | Additive Fact |
| `fact_employee_attrition` | `est_replacement_cost_low_usd` | `DOUBLE` | 0.00% | Benchmark scenario replacement cost (0.5x annual_income * attrition_flag; $0 for active). | Benchmark Scenario |
| `fact_employee_attrition` | `est_replacement_cost_mid_usd` | `DOUBLE` | 0.00% | Benchmark scenario replacement cost (1.0x annual_income * attrition_flag; $0 for active). | Benchmark Scenario |
| `fact_employee_attrition` | `est_replacement_cost_high_usd` | `DOUBLE` | 0.00% | Benchmark scenario replacement cost (1.5x annual_income * attrition_flag; $0 for active). | Benchmark Scenario |
| `fact_employee_attrition` | `replacement_cost_basis` | `VARCHAR` | 0.00% | Explicit benchmark provenance note tagging SHRM/Gallup multiplier assumptions. | Metadata |

</details>
