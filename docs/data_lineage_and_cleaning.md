# Kiểm soát Chất lượng & Minh bạch Nguồn Dữ liệu (Data Governance)

**Phụ trách:** Bùi Nhất Phong (`bnphongdata`)  
**Báo cáo Kiểm toán Chi tiết:** [data_quality_audit.json](../reports/outputs/data_quality_audit.json)

Tài liệu này tóm tắt cách dữ liệu nhân sự được làm sạch, kiểm tra và đối soát để Ban Giám đốc và bộ phận Nhân sự (HR) hoàn toàn yên tâm về độ tin cậy của mọi con số trong báo cáo.

---

## 1. Quy trình Đảm bảo Độ tin cậy Dữ liệu

```mermaid
flowchart LR
    RAW["1. Dữ liệu Gốc<br/>1,470 hồ sơ · 35 cột"]
    CLN["2. Làm sạch & Chuẩn hóa<br/>Phân nhóm thâm niên, lương, tuổi"]
    CHK["3. Kiểm toán Bẫy Dữ liệu<br/>Loại cột thừa · Chặn cột lương nhiễu · Kiểm tra PII"]
    SSOT["4. Kho Chuẩn & Đối soát<br/>100% khớp số lượng & tổng lương"]

    RAW --> CLN --> CHK --> SSOT
```

---

## 2. Ba Rủi ro Dữ liệu Đã Được Xử lý Triệt để

| Hạng mục Kiểm tra | Phát hiện Thực tế | Biện pháp Xử lý cho HR & Ban Giám đốc |
| :--- | :--- | :--- |
| **1. Dữ liệu trùng, thiếu & thừa** | `0` giá trị thiếu (null), `0` hồ sơ trùng mã nhân viên. Tuy nhiên có `3` cột hoàn toàn không biến động (`EmployeeCount=1`, `Over18=Y`, `StandardHours=80`). | Loại bỏ `3` cột hằng số khỏi mô hình phân tích để tránh làm nhiễu kết quả, vẫn giữ bản ghi gốc phục vụ kiểm toán. |
| **2. Bẫy dữ liệu lương giả lập** | `MonthlyIncome` phản ánh đúng cấu trúc cấp bậc (`JobLevel`, tương quan `r = 0.95`). Ngược lại, `DailyRate`, `HourlyRate`, `MonthlyRate` gần như độc lập (`|r| < 0.04`) và lệch gấp `2.2x – 3.0x` so với lương thực tế. | **Khóa chuẩn:** Chỉ sử dụng `MonthlyIncome` và `annual_income` (`MonthlyIncome × 12`) cho toàn bộ báo cáo lương, dashboard BI và chi phí thay thế. |
| **3. Bảo mật Thông tin Cá nhân (PII)** | Quét toàn bộ `35` cột cho thấy **không chứa tên, email, số điện thoại, CCCD hay địa chỉ**. | Mã `EmployeeNumber` được giữ dưới dạng mã định danh ẩn danh (`employee_id`), đảm bảo tuân thủ bảo mật dữ liệu nội bộ. |

---

## 3. Phân nhóm Nghiệp vụ & Theo dõi Lịch sử Nhân sự

Để Ban Giám đốc dễ theo dõi theo lát cắt quản trị, dữ liệu được chuẩn hóa thành các nhóm rõ ràng:
- **Nhóm Thâm niên (`tenure_band`):** `0–1 năm` (215 người) · `2–4 năm` (365) · `5–9 năm` (524) · `10+ năm` (366).
- **Nhóm Thu nhập (`income_band`):** `< $3,000` (395) · `$3,000–$5,999` (519) · `$6,000–$9,999` (275) · `$10,000+` (281).
- **Nhóm Độ tuổi (`age_band`):** `18–25` (123) · `26–35` (606) · `36–45` (468) · `46–55` (226) · `56+` (47).
- **Cập nhật Thay đổi Tổ chức (SCD):** Khi phòng ban đổi tên, hệ thống cập nhật trực tiếp để số liệu gộp thống nhất; khi chức danh (`JobRole`) hoặc cấp bậc (`JobLevel`) thay đổi theo thời gian, kho dữ liệu hỗ trợ lưu vết phiên bản hiệu lực và cấp bậc liền trước để phân tích tốc độ thăng tiến chính xác.

---

## 4. Bảng Đối soát Toàn vẹn Trước khi Trình Ban Giám đốc

| Tiêu chí Đối soát | Dữ liệu Gốc | Kho Chuẩn (Gold) | Kết quả |
| :--- | ---: | ---: | :--- |
| **Tổng số hồ sơ nhân sự** | `1,470` | `1,470` | Đạt (Khớp 100%) |
| **Nhân sự đang làm việc** | `1,233` | `1,233` | Đạt (Khớp 100%) |
| **Số nhân sự nghỉ việc** | `237` (`16.12%`) | `237` (`16.12%`) | Đạt (Khớp 100%) |
| **Hồ sơ thiếu / sai liên kết** | `0` | `0` | Đạt (An toàn) |
| **Tổng quỹ lương tháng (USD)** | `$9,559,309` | `$9,559,309` | Đạt (Khớp 100%) |
| **Tổng quỹ lương năm (USD)** | `$114,711,708` | `$114,711,708` | Đạt (Khớp 100%) |
| **Quỹ lương năm nhóm nghỉ việc** | `$13,614,492` | `$13,614,492` | Đạt (Khớp 100%) |

<details>
<summary>Phụ lục Kỹ thuật: Mô hình Star Schema & Chuẩn hóa Medallion (Dành cho Data/BI Team)</summary>

```mermaid
erDiagram
    dim_date ||--o{ fact_employee_attrition : "snapshot_date_sk"
    dim_employee ||--o{ fact_employee_attrition : "employee_sk"
    dim_department ||--o{ fact_employee_attrition : "department_sk"
    dim_job_role ||--o{ fact_employee_attrition : "job_role_sk"
    dim_education ||--o{ fact_employee_attrition : "education_sk"
```

- **Bronze:** `data/bronze/hr_attrition_bronze.parquet` (nguyên bản 35 cột + `_ingested_at`, `_source_file`, `_batch_id`, `_row_hash` SHA-256).
- **Silver:** `data/silver/hr_attrition_silver.parquet` (`snake_case`, gắn cờ kiểm toán, phân nhóm).
- **Gold:** `data/gold/hr_analytics.duckdb` (`5` bảng Dimension có dòng sentinel `sk = -1` + `1` bảng Fact `fact_employee_attrition`).

</details>
