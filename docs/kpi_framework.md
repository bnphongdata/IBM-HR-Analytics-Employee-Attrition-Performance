# Khung Chỉ số Nhân sự & Chi phí Nghỉ việc (KPI Framework)

**Phụ trách:** Bùi Nhất Phong (`bnphongdata`)  
**Phạm vi áp dụng:** `1,470` nhân sự (`1,233` đang làm việc · `237` nghỉ việc · tỷ lệ nghỉ việc `16.12%`)  
**Nguồn số liệu chuẩn (SSOT):** Kho dữ liệu `hr_analytics.duckdb`

---

## 1. Bức tranh Tổng thể: Chi phí & Động lực Nghỉ việc

```mermaid
flowchart LR
    COST["Tác động Chi phí Thay thế Giả định<br/>Kịch bản chuẩn 1.0x: $13,614,492"]
    RATE["Tỷ lệ Nghỉ việc Toàn công ty<br/>16.12% (237 / 1,470 nhân sự)"]
    PAY["Quỹ lương năm Nhóm nghỉ việc<br/>$13,614,492 (TB $57,445/người)"]
    BENCH["Hệ số Thay thế (SHRM/Gallup)<br/>Thấp 0.5x ($6.81M) · Chuẩn 1.0x ($13.61M) · Cao 1.5x ($20.42M)"]

    D1["Làm thêm giờ (OverTime)<br/>30.53% vs 10.44%"]
    D2["Nhân sự mới & Cấp bậc 1<br/>Tỷ lệ vượt 50% khi kèm OT"]
    D3["Khối Kinh doanh (Sales)<br/>Sales Rep 39.76% · Sales Exec $5.12M"]

    COST --> RATE
    COST --> PAY
    COST --> BENCH
    RATE --> D1
    RATE --> D2
    RATE --> D3
```

> [!IMPORTANT]
> **Lưu ý minh bạch Tài chính (Dành cho CFO & Ban Giám đốc):** Dữ liệu nhân sự gốc chỉ ghi nhận **thu nhập cơ bản hàng tháng (`MonthlyIncome`)**, không có sổ kế toán chi phí tuyển dụng, đào tạo hay năng suất mất đi. Do đó, các mức **`0.5x / 1.0x / 1.5x`** là **kịch bản ước tính tham chiếu theo chuẩn ngành SHRM/Gallup**, dùng để lượng hóa mức độ rủi ro ngân sách — **không phải chi phí thực chi trên sổ sách**.

---

## 2. Bộ Chỉ số Chuẩn Thống nhất (Single Source of Truth)

| Chỉ số (KPI) | Số liệu Chuẩn | Ý nghĩa Quản trị cho HR & Ban Giám đốc | Cách tính Dễ hiểu | Bộ phận Sở hữu |
| :--- | ---: | :--- | :--- | :--- |
| **Tổng Quy mô Nhân sự** | **1,470** | Toàn bộ nhân sự trong kỳ đánh giá | Đếm tổng số hồ sơ nhân sự duy nhất | People Analytics |
| **Nhân sự Đang làm việc** | **1,233** | Lực lượng nòng cốt hiện hữu (`83.88%`) | Tổng nhân sự trừ nhóm đã nghỉ | HRBP / Vận hành |
| **Số ca Nghỉ việc** | **237** | Tổng số nhân sự rời công ty | Đếm nhân sự có trạng thái nghỉ việc (`Yes`) | HRBP / People Analytics |
| **Tỷ lệ Nghỉ việc (%)** | **16.12%** | Chỉ báo sức khỏe ổn định tổ chức | `Số ca nghỉ việc ÷ Tổng nhân sự` | CHRO / Ban Giám đốc |
| **Tỷ lệ Làm thêm giờ (%)** | **28.30%** | Áp lực tải công việc (`416 / 1,470` người) | `Số người có OverTime ÷ Tổng nhân sự` | Vận hành / HRBP |
| **Quỹ lương Tháng (USD)** | **$9,559,309** | Tổng chi trả thu nhập cơ bản hàng tháng | Tổng `MonthlyIncome` toàn công ty | CFO / C&B |
| **Quỹ lương Năm (USD)** | **$114,711,708** | Tổng quỹ lương quy đổi 12 tháng | `Quỹ lương tháng × 12` | CFO / C&B |
| **Quỹ lương Năm Nhóm Nghỉ việc** | **$13,614,492** | Quy mô thu nhập gắn với 237 vị trí rời đi | Tổng lương năm của `237` người nghỉ việc | CFO / CHRO |
| **Chi phí Thay thế — Thấp (0.5x)** | **$6,807,246** | Kịch bản thận trọng (vị trí phổ thông) | `0.5 × Quỹ lương năm nhóm nghỉ việc` | CFO / Tuyển dụng |
| **Chi phí Thay thế — Chuẩn (1.0x)** | **$13,614,492** | Kịch bản cơ sở cho lập ngân sách rủi ro | `1.0 × Quỹ lương năm nhóm nghỉ việc` | CFO / Tuyển dụng |
| **Chi phí Thay thế — Cao (1.5x)** | **$20,421,738** | Kịch bản vị trí chuyên môn cao / khó thay | `1.5 × Quỹ lương năm nhóm nghỉ việc` | CFO / Tuyển dụng |
| **Rủi ro Bình quân / Nhân sự** | **$9,262** | Mức phơi nhiễm thay thế chia đều đầu người | `Kịch bản chuẩn 1.0x ÷ 1,470 nhân sự` | CFO / HRBP |

---

## 3. Ba Nguyên tắc Đọc số Chuẩn cho Ban Điều hành

1. **Chỉ dùng Thu nhập Tháng (`MonthlyIncome`) để tính lương & chi phí:** Các cột `DailyRate`, `HourlyRate`, `MonthlyRate` trong bộ dữ liệu gốc là số giả lập ngẫu nhiên, không khớp với cấp bậc hay bảng lương thực tế — tuyệt đối không dùng để ra quyết định C&B.
2. **Ưu tiên Trung vị (Median) khi nhìn dữ liệu Lương & Thâm niên:** Vì thu nhập cấp quản lý kéo số trung bình lên cao, **Trung vị** phản ánh chính xác hơn mức sống của đa số nhân sự (nhóm nghỉ việc có trung vị lương **`$3,202/tháng`**, thấp hơn **`$2,002`** so với nhóm ở lại là **`$5,204/tháng`**).
3. **Phân biệt rõ `%` và `điểm % (pp)`:** Khi tỷ lệ nghỉ việc tăng từ `10.44%` (không OT) lên `30.53%` (có OT), mức chênh lệch tuyệt đối là **`+20.09 điểm % (pp)`**, còn rủi ro tương đối cao gấp **`2.92 lần`**. Dùng đúng thuật ngữ giúp HR và Tài chính tránh hiểu nhầm khi báo cáo Hội đồng Quản trị.
