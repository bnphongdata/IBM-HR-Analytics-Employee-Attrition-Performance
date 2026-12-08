"""Bilingual Executive DOCX Report Generator (English & Vietnamese CEO/Board Reports).

Generates publication-grade executive deliverables directly from the reconciled
Gold DuckDB Star Schema, data quality audit JSON, statistical summary JSON, and
inspected 200-DPI PNG visualizations.

Author: Bùi Nhất Phong (bnphongdata)
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AUDIT_PATH = PROJECT_ROOT / "reports" / "outputs" / "data_quality_audit.json"
DEFAULT_STATS_PATH = PROJECT_ROOT / "reports" / "outputs" / "statistical_summary.json"
DEFAULT_DUCKDB_PATH = PROJECT_ROOT / "data" / "gold" / "hr_analytics.duckdb"
DEFAULT_FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
DEFAULT_REPORTS_DIR = PROJECT_ROOT / "reports"

AUTHOR_NAME = "Bùi Nhất Phong (bnphongdata)"

# Executive color palette (aligned with charts.py)
HEX_NAVY = "1B365D"
HEX_SLATE = "4A6572"
HEX_AMBER = "E69F00"
HEX_CRIMSON = "D55E00"
HEX_TEAL = "009E73"
HEX_LIGHT_BG = "F8FAFC"
HEX_CALLOUT_BG = "EFF6FF"
HEX_WARN_BG = "FFF7ED"
HEX_BORDER = "CBD5E1"

RGB_NAVY = RGBColor(0x1B, 0x36, 0x5D)
RGB_SLATE = RGBColor(0x4A, 0x65, 0x72)
RGB_CRIMSON = RGBColor(0xD5, 0x5E, 0x00)
RGB_TEXT = RGBColor(0x1E, 0x29, 0x3B)
RGB_MUTED = RGBColor(0x47, 0x55, 0x69)
RGB_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_FAMILY = "Calibri"

FIGURE_SPECS = [
    (
        "01_attrition_driver_forest_wilson_ci.png",
        "Figure 1: Key Attrition Drivers with 95% Wilson Score Confidence Intervals",
        "Hình 1: Các yếu tố liên quan đến tỷ lệ nghỉ việc với Khoảng tin cậy Wilson 95%",
    ),
    (
        "02_job_role_risk_vs_replacement_cost.png",
        "Figure 2: Job Role Attrition Risk vs. Assumed Replacement Cost Exposure (1.0x Benchmark)",
        "Hình 2: Rủi ro nghỉ việc theo vai trò vs. Chi phí thay thế giả định (Chuẩn 1.0x lương năm)",
    ),
    (
        "03_income_tenure_distribution_forensics.png",
        "Figure 3: Monthly Income & Company Tenure Distribution Forensics (Leavers vs. Active)",
        "Hình 3: Phân tích phân phối thu nhập tháng và thâm niên (Nghỉ việc vs. Đang làm việc)",
    ),
    (
        "04_kaplan_meier_tenure_survival.png",
        "Figure 4: Kaplan-Meier Snapshot Retention Curves by Overtime Status (Cross-Sectional Censoring)",
        "Hình 4: Đường cong giữ chân Kaplan-Meier theo tình trạng Làm thêm giờ (Dữ liệu cắt ngang)",
    ),
    (
        "05_kitagawa_mix_shift_and_multivariate_odds.png",
        "Figure 5: Kitagawa Mix-Shift Decomposition & VIF-Clean Multivariate Odds Ratios",
        "Hình 5: Phân rã Kitagawa (Tỷ lệ thuần vs. Cơ cấu) & Tỷ số Chênh đa biến sau kiểm soát VIF",
    ),
    (
        "06_interaction_heatmap_overtime_role_tenure.png",
        "Figure 6: Compounding Risk Heatmap — Overtime x Job Level & Tenure Band",
        "Hình 6: Bản đồ nhiệt rủi ro cộng hưởng — Làm thêm giờ x Cấp bậc & Thâm niên",
    ),
]


def _set_cell_shading(cell: Any, fill_hex: str) -> None:
    """Apply background shading to a table cell."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def _set_cell_margins(
    cell: Any, top: int = 80, bottom: int = 80, left: int = 110, right: int = 110
) -> None:
    """Set compact cell padding in twips (1/20 pt)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_table_borders(table: Any, border_color: str = HEX_BORDER) -> None:
    """Apply clean horizontal-first executive borders to a Word table."""
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="8" w:space="0" w:color="{HEX_NAVY}"/>'
        f'  <w:bottom w:val="single" w:sz="8" w:space="0" w:color="{HEX_NAVY}"/>'
        f'  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _add_page_number_field(run: Any) -> None:
    """Insert a Word dynamic PAGE field into a run."""
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _configure_document(
    doc: Document,
    title: str,
    subject: str,
    header_text: str,
    footer_left: str,
) -> None:
    """Configure margins, core properties, typography, header, and footer."""
    doc.core_properties.author = AUTHOR_NAME
    doc.core_properties.title = title
    doc.core_properties.subject = subject
    doc.core_properties.comments = (
        f"Prepared by {AUTHOR_NAME}. Reconciled to Gold DuckDB Star Schema and BH-FDR stats."
    )

    normal = doc.styles["Normal"]
    normal.font.name = FONT_FAMILY
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGB_TEXT
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.15

    section = doc.sections[0]
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    section.different_first_page_header_footer = True

    header = section.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hrun = hp.add_run(header_text)
    hrun.font.name = FONT_FAMILY
    hrun.font.size = Pt(8.5)
    hrun.font.color.rgb = RGB_MUTED

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    frun_l = fp.add_run(f"{footer_left}    |    ")
    frun_l.font.name = FONT_FAMILY
    frun_l.font.size = Pt(8.5)
    frun_l.font.color.rgb = RGB_MUTED
    frun_p_lbl = fp.add_run("Page ")
    frun_p_lbl.font.name = FONT_FAMILY
    frun_p_lbl.font.size = Pt(8.5)
    frun_p_lbl.font.color.rgb = RGB_MUTED
    frun_p = fp.add_run()
    frun_p.font.name = FONT_FAMILY
    frun_p.font.size = Pt(8.5)
    frun_p.font.color.rgb = RGB_MUTED
    _add_page_number_field(frun_p)


def _add_section_heading(doc: Document, text: str) -> None:
    """Add an executive Navy H1 heading with bottom accent rule."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.font.name = FONT_FAMILY
    run.font.size = Pt(14.5)
    run.font.bold = True
    run.font.color.rgb = RGB_NAVY
    p_pr = p._p.get_or_add_pPr()
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="8" w:space="3" w:color="{HEX_NAVY}"/>'
        f"</w:pBdr>"
    )
    p_pr.append(p_bdr)


def _add_sub_heading(doc: Document, text: str) -> None:
    """Add a Slate H2 subheading."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.font.name = FONT_FAMILY
    run.font.size = Pt(11.5)
    run.font.bold = True
    run.font.color.rgb = RGB_SLATE


def _add_callout_box(
    doc: Document,
    title: str,
    body_lines: list[str],
    fill_hex: str = HEX_CALLOUT_BG,
    border_hex: str = HEX_NAVY,
) -> None:
    """Insert a shaded single-cell callout panel with left accent border."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(7.0)
    _set_cell_shading(cell, fill_hex)
    _set_cell_margins(cell, top=110, bottom=110, left=160, right=140)
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'  <w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
        f"</w:tcBorders>"
    )
    tc_pr.append(borders)

    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_after = Pt(4)
    r_title = p0.add_run(title)
    r_title.font.name = FONT_FAMILY
    r_title.font.size = Pt(11)
    r_title.font.bold = True
    r_title.font.color.rgb = RGB_NAVY if border_hex == HEX_NAVY else RGB_CRIMSON

    for idx, line in enumerate(body_lines):
        p = cell.add_paragraph()
        p.paragraph_format.space_after = Pt(2 if idx < len(body_lines) - 1 else 0)
        p.paragraph_format.line_spacing = 1.12
        r = p.add_run(line)
        r.font.name = FONT_FAMILY
        r.font.size = Pt(9.8)
        r.font.color.rgb = RGB_TEXT

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _add_bullet(doc: Document, lead: str, body: str) -> None:
    """Add a styled bullet with bold lead-in phrase."""
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3.5)
    p.paragraph_format.line_spacing = 1.12
    r1 = p.add_run(lead)
    r1.font.name = FONT_FAMILY
    r1.font.size = Pt(10.2)
    r1.font.bold = True
    r1.font.color.rgb = RGB_NAVY
    r2 = p.add_run(body)
    r2.font.name = FONT_FAMILY
    r2.font.size = Pt(10.2)
    r2.font.color.rgb = RGB_TEXT


def _add_styled_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    right_align_cols: set[int] | None = None,
) -> None:
    """Render an executive data table with Navy header and zebra striping."""
    right_cols = right_align_cols or set()
    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)

    hdr_cells = table.rows[0].cells
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))

    for col_idx, text in enumerate(headers):
        cell = hdr_cells[col_idx]
        cell.width = Inches(col_widths[col_idx])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(cell, HEX_NAVY)
        _set_cell_margins(cell, top=90, bottom=90, left=90, right=90)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if col_idx in right_cols else WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(text)
        run.font.name = FONT_FAMILY
        run.font.size = Pt(9.2)
        run.font.bold = True
        run.font.color.rgb = RGB_WHITE

    for r_idx, row_vals in enumerate(rows):
        row = table.rows[r_idx + 1]
        r_tr_pr = row._tr.get_or_add_trPr()
        r_tr_pr.append(OxmlElement("w:cantSplit"))
        bg_hex = HEX_LIGHT_BG if r_idx % 2 == 1 else "FFFFFF"
        for col_idx, val in enumerate(row_vals):
            cell = row.cells[col_idx]
            cell.width = Inches(col_widths[col_idx])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_shading(cell, bg_hex)
            _set_cell_margins(cell, top=70, bottom=70, left=90, right=90)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = (
                WD_ALIGN_PARAGRAPH.RIGHT if col_idx in right_cols else WD_ALIGN_PARAGRAPH.LEFT
            )
            run = p.add_run(val)
            run.font.name = FONT_FAMILY
            run.font.size = Pt(9.0)
            if col_idx == 0:
                run.font.bold = True
                run.font.color.rgb = RGB_NAVY
            else:
                run.font.color.rgb = RGB_TEXT

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _add_figure(
    doc: Document,
    image_path: Path,
    caption: str,
    interpretation: str,
) -> None:
    """Embed an inspected PNG figure at full executive width with caption."""
    if not image_path.exists():
        raise FileNotFoundError(f"Expected chart PNG not found: {image_path}")

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(image_path), width=Inches(6.75))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_cap.paragraph_format.space_after = Pt(7)
    r_cap = p_cap.add_run(f"{caption} — ")
    r_cap.font.name = FONT_FAMILY
    r_cap.font.size = Pt(9.2)
    r_cap.font.bold = True
    r_cap.font.color.rgb = RGB_NAVY
    r_int = p_cap.add_run(interpretation)
    r_int.font.name = FONT_FAMILY
    r_int.font.size = Pt(9.2)
    r_int.font.italic = True
    r_int.font.color.rgb = RGB_MUTED


def _add_cover_page(
    doc: Document,
    kicker: str,
    title: str,
    subtitle: str,
    meta_rows: list[list[str]],
    disclaimer: str,
) -> None:
    """Render a clean executive cover page and advance to page 2."""
    p_kicker = doc.add_paragraph()
    p_kicker.paragraph_format.space_before = Pt(28)
    p_kicker.paragraph_format.space_after = Pt(8)
    rk = p_kicker.add_run(kicker)
    rk.font.name = FONT_FAMILY
    rk.font.size = Pt(10.5)
    rk.font.bold = True
    rk.font.color.rgb = RGB_CRIMSON

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(10)
    rt = p_title.add_run(title)
    rt.font.name = FONT_FAMILY
    rt.font.size = Pt(24)
    rt.font.bold = True
    rt.font.color.rgb = RGB_NAVY

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(22)
    rs = p_sub.add_run(subtitle)
    rs.font.name = FONT_FAMILY
    rs.font.size = Pt(12.5)
    rs.font.color.rgb = RGB_SLATE

    _add_styled_table(
        doc,
        headers=[meta_rows[0][0], meta_rows[0][1]],
        rows=meta_rows[1:],
        col_widths=[2.3, 4.7],
    )

    p_disc = doc.add_paragraph()
    p_disc.paragraph_format.space_before = Pt(18)
    rd = p_disc.add_run(disclaimer)
    rd.font.name = FONT_FAMILY
    rd.font.size = Pt(9.2)
    rd.font.italic = True
    rd.font.color.rgb = RGB_MUTED

    doc.add_page_break()


def _save_docx_safely(doc: Document, target_path: Path) -> Path:
    """Save DOCX to target_path; if Windows file lock occurs, write timestamped fallback."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        doc.save(str(target_path))
        return target_path
    except PermissionError:
        ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        fallback_path = target_path.with_name(f"{target_path.stem}_{ts}{target_path.suffix}")
        logger.warning(
            "PermissionError writing locked file %s; saving fallback to %s",
            target_path,
            fallback_path,
        )
        doc.save(str(fallback_path))
        return fallback_path


def _load_reconciled_context(
    audit_path: Path,
    stats_path: Path,
    duckdb_path: Path,
) -> dict[str, Any]:
    """Load and index all verified Gold, audit, and statistical facts."""
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    stats = json.loads(stats_path.read_text(encoding="utf-8"))

    with duckdb.connect(str(duckdb_path), read_only=True) as con:
        role_rows = con.execute(
            """
            SELECT
                r.job_role,
                COUNT(*) AS headcount,
                SUM(f.attrition_flag) AS leavers,
                ROUND(100.0 * AVG(f.attrition_flag), 2) AS attrition_rate_pct,
                ROUND(MEDIAN(f.monthly_income), 0) AS median_monthly_income,
                SUM(CASE WHEN f.attrition_flag = 1 THEN f.est_replacement_cost_low_usd ELSE 0 END) AS low_usd,
                SUM(CASE WHEN f.attrition_flag = 1 THEN f.est_replacement_cost_mid_usd ELSE 0 END) AS mid_usd,
                SUM(CASE WHEN f.attrition_flag = 1 THEN f.est_replacement_cost_high_usd ELSE 0 END) AS high_usd
            FROM fact_employee_attrition f
            JOIN dim_job_role r ON f.job_role_sk = r.job_role_sk
            GROUP BY r.job_role
            ORDER BY mid_usd DESC
            """
        ).fetchall()

        dept_rows = con.execute(
            """
            SELECT
                d.department_name,
                COUNT(*) AS headcount,
                SUM(f.attrition_flag) AS leavers,
                ROUND(100.0 * AVG(f.attrition_flag), 2) AS attrition_rate_pct,
                SUM(CASE WHEN f.attrition_flag = 1 THEN f.est_replacement_cost_mid_usd ELSE 0 END) AS mid_usd
            FROM fact_employee_attrition f
            JOIN dim_department d ON f.department_sk = d.department_sk
            GROUP BY d.department_name
            ORDER BY attrition_rate_pct DESC
            """
        ).fetchall()

    cont_map = {x["feature"]: x for x in stats["hypothesis_testing"]["continuous_tests"]}
    cat_map = {x["feature"]: x for x in stats["hypothesis_testing"]["categorical_tests"]}
    cat_sub_map = {
        feat: {s["category"]: s for s in obj["subgroups"]} for feat, obj in cat_map.items()
    }
    kit_map = {c["id"]: c for c in stats["kitagawa_confounding"]["comparisons"]}
    logit_coeffs = {
        c["feature"]: c for c in stats["multivariate_modeling"]["statsmodels_logit_hc3"]["coefficients"]
    }
    ot_jl_map = {
        (r["over_time"], str(r["job_level"])): r
        for r in stats["interaction_breakdowns"]["over_time_x_job_level"]
    }
    ot_tb_map = {
        (r["over_time"], r["tenure_band"]): r
        for r in stats["interaction_breakdowns"]["over_time_x_tenure_band"]
    }

    return {
        "audit": audit,
        "stats": stats,
        "role_rows": role_rows,
        "dept_rows": dept_rows,
        "cont": cont_map,
        "cat": cat_map,
        "cat_sub": cat_sub_map,
        "kit": kit_map,
        "logit": logit_coeffs,
        "ot_jl": ot_jl_map,
        "ot_tb": ot_tb_map,
    }


def _fmt_pct(val: float, decimals: int = 2) -> str:
    return f"{val * 100:.{decimals}f}%"


def _fmt_pp(val: float, decimals: int = 2) -> str:
    sign = "+" if val > 0 else ""
    return f"{sign}{val * 100:.{decimals}f} pp"


def _fmt_usd(val: float) -> str:
    return f"${val:,.0f}"


def _build_english_report(ctx: dict[str, Any], figures_dir: Path) -> Document:
    """Build the English CEO / CHRO / CFO Executive Report."""
    doc = Document()
    audit_gold = ctx["audit"]["gold"]["quality_gates"]["reconciliation"]
    audit_silver = ctx["audit"]["silver"]
    stats = ctx["stats"]
    cont = ctx["cont"]
    cat = ctx["cat"]
    cat_sub = ctx["cat_sub"]
    kit = ctx["kit"]
    logit = ctx["logit"]
    ot_jl = ctx["ot_jl"]
    ot_tb = ctx["ot_tb"]
    surv = stats["survival_analysis"]
    mv = stats["multivariate_modeling"]
    cv = mv["sklearn_stratified_5fold_cv"]
    hc3 = mv["statsmodels_logit_hc3"]
    pilot = stats["retention_pilot_experiment"]

    total_n = int(audit_gold["gold_fact_rows"])
    leavers_n = int(audit_gold["gold_attritions"])
    active_n = int(audit_gold["active_headcount"])
    attr_rate_pct = float(audit_gold["attrition_rate_pct"])

    _configure_document(
        doc,
        title="IBM HR Attrition & Retention — Executive Diagnostic & Action Plan (EN)",
        subject="CEO / CHRO / CFO Attrition Risk, Confounding & Financial Exposure Report",
        header_text=f"IBM HR Attrition Executive Diagnostic (N={total_n:,}) | {AUTHOR_NAME}",
        footer_left=f"Author: {AUTHOR_NAME} | Reconciled to Gold Star Schema (N={total_n:,}, Leavers={leavers_n})",
    )

    _add_cover_page(
        doc,
        kicker="EXECUTIVE WORKFORCE ANALYTICS BRIEFING  |  CEO · CHRO · CFO",
        title="IBM HR Attrition Diagnostic, Confounding Audit & 90-Day Retention Roadmap",
        subtitle=(
            "Medallion Data Engineering, BH-FDR Non-Parametric Forensics, Kitagawa Mix-Shift "
            "Decomposition, Kaplan-Meier Survival & Benchmark Replacement Cost Scenarios"
        ),
        meta_rows=[
            ["Governance Attribute", "Verified Specification"],
            ["Author & Lead Architect", AUTHOR_NAME],
            ["Snapshot Scope", f"N = {total_n:,} employees ({active_n:,} active, {leavers_n} leavers = {attr_rate_pct:.2f}%)"],
            ["Single Source of Truth", "Gold Kimball Star Schema (data/gold/hr_analytics.duckdb)"],
            ["Statistical Guardrails", "Benjamini-Hochberg FDR (28 tests), HC3 Logit, VIF < 5, n >= 30"],
            ["Financial Scenario Note", "0.5x / 1.0x / 1.5x SHRM/Gallup annual salary benchmarks (assumed, not ledger cost)"],
            ["Report Date (UTC)", datetime.now(UTC).strftime("%Y-%m-%d")],
        ],
        disclaimer=(
            "Methodological Discipline: All findings are derived from an observational cross-sectional "
            "snapshot (N=1,470). Predictive associations (Mann-Whitney, Chi-Square, Logistic Regression, "
            "Kaplan-Meier) identify elevated risk segments and do not constitute causal proof without "
            "prospective randomized controlled trials (RCT) or Difference-in-Differences (DiD)."
        ),
    )

    # 1. BLUF Executive Summary
    _add_section_heading(doc, "1. BLUF Executive Summary (Bottom Line Up Front)")
    ot_yes = cat_sub["over_time"]["Yes"]
    ot_no = cat_sub["over_time"]["No"]
    l1_ot_yes = ot_jl[("Yes", "1")]
    early_ot_yes = ot_tb[("Yes", "0-1 yrs")]
    kit_dept = kit["department_by_job_level"]
    or_ot = logit["over_time_flag"]

    _add_callout_box(
        doc,
        "DECISION BRIEF: WHERE ATTRITION IS CONCENTRATED & WHAT TO DO NEXT",
        [
            f"• Baseline Exposure: Across {total_n:,} employees, {leavers_n} departed ({attr_rate_pct:.2f}%), carrying {_fmt_usd(audit_gold['leaver_annual_income_sum_usd'])} in annualized base payroll. Under assumed SHRM/Gallup replacement cost benchmarks (0.5x / 1.0x / 1.5x annual salary), modeled replacement exposure spans {_fmt_usd(audit_gold['est_replacement_cost_low_0_5x_usd'])} to {_fmt_usd(audit_gold['est_replacement_cost_high_1_5x_usd'])} (Mid 1.0x = {_fmt_usd(audit_gold['est_replacement_cost_mid_1_0x_usd'])}).",
            f"• Dominant Operational Signal — Overtime: Employees working overtime (n={ot_yes['n']}) experience {_fmt_pct(ot_yes['attrition_rate'])} attrition (95% Wilson CI [{_fmt_pct(ot_yes['wilson_ci_low'])}, {_fmt_pct(ot_yes['wilson_ci_high'])}]) vs. {_fmt_pct(ot_no['attrition_rate'])} for non-overtime staff (RR = {ot_yes['relative_risk_vs_ref']:.2f}x, BH-FDR q = {cat['over_time']['fdr_q_value']:.2e}). In VIF-clean HC3 logistic regression, overtime remains the #1 predictor (OR = {or_ot['odds_ratio']:.2f}, 95% CI [{or_ot['or_ci_low']:.2f}, {or_ot['or_ci_high']:.2f}]).",
            f"• Compounding Burnout Hotspots: When overtime combines with Entry-Level (JobLevel 1, n={l1_ot_yes['n']}), attrition reaches {_fmt_pct(l1_ot_yes['attrition_rate'])}; with Early Tenure (0-1 yrs, n={early_ot_yes['n']}), it hits {_fmt_pct(early_ot_yes['attrition_rate'])}.",
            f"• Hidden Commercial Risk (Kitagawa Confounding): Sales aggregate attrition ({_fmt_pct(kit_dept['agg_period_1'])}) exceeds R&D ({_fmt_pct(kit_dept['agg_period_0'])}) by {_fmt_pp(kit_dept['total_change'])}, but JobLevel mix-shift ({_fmt_pp(kit_dept['mix_shift_effect'])}) masks half of the true within-level gap ({_fmt_pp(kit_dept['pure_rate_effect'])} pure rate effect).",
            "• Immediate 90-Day Action: Launch a controlled Overtime & Onboarding Relief Pilot targeting Entry-Level overtime staff (n=156) and Sales Executives (top dollar exposure at $5,122,476 Mid benchmark) with explicit holdout/stepped-wedge evaluation.",
        ],
    )

    # 2. KPI Scorecard Table
    _add_section_heading(doc, "2. Reconciled Executive KPI Scorecard")
    inc_yes = stats["distribution_forensics"]["monthly_income"]["attrition_yes"]
    inc_no = stats["distribution_forensics"]["monthly_income"]["attrition_no"]
    ten_yes = stats["distribution_forensics"]["years_at_company"]["attrition_yes"]
    ten_no = stats["distribution_forensics"]["years_at_company"]["attrition_no"]
    km_ot_yes_5y = surv["by_over_time"]["groups"]["Yes"]["retention_at_years"]["5"]
    km_ot_no_5y = surv["by_over_time"]["groups"]["No"]["retention_at_years"]["5"]

    kpi_rows = [
        ["Total Workforce Snapshot", f"{total_n:,} employees", "100% reconciled: Bronze = Silver = Gold Fact"],
        ["Active / Retained Headcount", f"{active_n:,} employees", "83.88% retained at snapshot date"],
        ["Observed Attrition Count & Rate", f"{leavers_n} leavers ({attr_rate_pct:.2f}%)", "95% Wilson CI centered at 16.12%"],
        ["Total Monthly / Annual Base Payroll", f"{_fmt_usd(audit_gold['silver_monthly_income_sum_usd'])} / {_fmt_usd(audit_gold['silver_annual_income_sum_usd'])}", "Canonical pay measure: monthly_income"],
        ["Leaver Annualized Base Payroll", _fmt_usd(audit_gold["leaver_annual_income_sum_usd"]), "Equals 1.0x Mid benchmark base"],
        ["Assumed Replacement Cost (0.5x / 1.0x / 1.5x)", f"{_fmt_usd(audit_gold['est_replacement_cost_low_0_5x_usd'])} / {_fmt_usd(audit_gold['est_replacement_cost_mid_1_0x_usd'])} / {_fmt_usd(audit_gold['est_replacement_cost_high_1_5x_usd'])}", "SHRM/Gallup assumed benchmark scenarios (not ledger cost)"],
        ["Median Monthly Income (Leavers vs. Active)", f"{_fmt_usd(inc_yes['median'])} vs. {_fmt_usd(inc_no['median'])}", f"Gap = -{_fmt_usd(abs(cont['monthly_income']['bootstrap_median_diff']['observed_diff']))}; Cliff's delta = {cont['monthly_income']['cliffs_delta']:.3f}"],
        ["Median Company Tenure (Leavers vs. Active)", f"{ten_yes['median']:.1f} yrs vs. {ten_no['median']:.1f} yrs", f"IQR: {ten_yes['iqr']:.1f} vs. {ten_no['iqr']:.1f} yrs; Cliff's delta = {cont['years_at_company']['cliffs_delta']:.3f}"],
        ["OverTime Attrition Rate (Yes vs. No)", f"{_fmt_pct(ot_yes['attrition_rate'])} vs. {_fmt_pct(ot_no['attrition_rate'])}", f"+20.09 pp gap; RR = {ot_yes['relative_risk_vs_ref']:.2f}x; q = {cat['over_time']['fdr_q_value']:.2e}"],
        ["5-Year KM Snapshot Retention (OT Yes vs. No)", f"{_fmt_pct(km_ot_yes_5y)} vs. {_fmt_pct(km_ot_no_5y)}", f"Log-Rank chi2 = {surv['by_over_time']['logrank_test']['test_statistic']:.2f}, p = {surv['by_over_time']['logrank_test']['p_value']:.2e}"],
        ["Multivariate Model Discrimination (5-Fold CV)", f"ROC-AUC {cv['roc_auc_mean']:.4f} (SD {cv['roc_auc_std']:.4f})", f"PR-AUC = {cv['pr_auc_mean']:.4f}; Brier = {cv['brier_score_mean']:.4f}; McFadden R2 = {hc3['pseudo_r2_mcfadden']:.4f}"],
    ]
    _add_styled_table(
        doc,
        headers=["Executive KPI / Metric", "Verified Value", "Audit / Statistical Context"],
        rows=kpi_rows,
        col_widths=[2.5, 2.0, 2.5],
    )

    # 3. Data Engineering & Methodology Guardrails
    _add_section_heading(doc, "3. Data Integrity, Pay Audit & Methodology Guardrails")
    rate_corr = audit_silver["synthetic_rate_trap_audit"]["correlations_with_monthly_income"]
    _add_bullet(
        doc,
        "100% Medallion Reconciliation & Zero PII: ",
        f"Bronze ({audit_gold['silver_rows']:,} rows, 39 cols), Silver ({audit_gold['silver_rows']:,} rows, 54 cols, 0 nulls, 0 duplicate IDs), and Gold Kimball Star Schema (5 dimensions with sk = -1 Unknown sentinels + fact_employee_attrition with 0 orphan FKs) reconcile identically on headcount, attrition (237), and payroll ({_fmt_usd(audit_gold['gold_monthly_income_sum_usd'])}/mo).",
    )
    _add_bullet(
        doc,
        "Zero-Variance & Synthetic Rate Trap Resolution: ",
        f"Three constant columns (EmployeeCount=1, Over18='Y', StandardHours=80) were excluded from modeling. Pay forensics confirmed MonthlyIncome is the sole canonical compensation measure (r = {rate_corr['job_level']:.4f} with JobLevel, r = {rate_corr['total_working_years']:.4f} with TotalWorkingYears), whereas DailyRate (r = {rate_corr['daily_rate']:.4f}), HourlyRate (r = {rate_corr['hourly_rate']:.4f}), and MonthlyRate (r = {rate_corr['monthly_rate']:.4f}) are synthetic noise unrelated to pay grade.",
    )
    _add_bullet(
        doc,
        "Statistical Discipline (Non-Parametric + BH-FDR): ",
        f"Because income and tenure exhibit strong right-skew (MonthlyIncome skewness = {stats['distribution_forensics']['monthly_income']['overall']['skewness']:.2f}, 118 MAD outliers), all group comparisons rely on Mann-Whitney U with Cliff's Delta, Chi-Square with Cramer's V, Wilson 95% CIs, and Benjamini-Hochberg FDR across all {stats['hypothesis_testing']['fdr_summary']['total_tests']} tests ({stats['hypothesis_testing']['fdr_summary']['significant_count']} significant at q < 0.05).",
    )

    # 4. Quantified Pain Points
    _add_section_heading(doc, "4. Quantified Pain Points & Multi-Method Diagnostics")
    _add_sub_heading(doc, "4.1 Robust Distributional Gaps (Median / IQR & Cliff's Delta)")
    cont_rows = []
    for feat_key, label in [
        ("total_working_years", "Total Working Years (yrs)"),
        ("monthly_income", "Monthly Income (USD)"),
        ("years_at_company", "Years at Company (yrs)"),
        ("years_in_current_role", "Years in Current Role (yrs)"),
        ("years_with_curr_manager", "Years with Curr. Manager (yrs)"),
        ("age", "Age (years)"),
        ("distance_from_home", "Commute Distance (miles)"),
        ("percent_salary_hike", "Salary Hike % (Non-Sig.)"),
        ("hourly_rate", "Hourly Rate [Synthetic, Non-Sig.]"),
    ]:
        c = cont[feat_key]
        is_usd = feat_key == "monthly_income"
        med_y = _fmt_usd(c["attrition_yes_median"]) if is_usd else f"{c['attrition_yes_median']:.1f}"
        iqr_y = _fmt_usd(c["attrition_yes_iqr"]) if is_usd else f"{c['attrition_yes_iqr']:.1f}"
        med_n = _fmt_usd(c["attrition_no_median"]) if is_usd else f"{c['attrition_no_median']:.1f}"
        iqr_n = _fmt_usd(c["attrition_no_iqr"]) if is_usd else f"{c['attrition_no_iqr']:.1f}"
        cont_rows.append([
            label,
            f"{med_y} (IQR {iqr_y})",
            f"{med_n} (IQR {iqr_n})",
            f"{c['cliffs_delta']:+.3f} ({c['effect_magnitude']})",
            f"{c['fdr_q_value']:.2e}" if c["fdr_q_value"] < 0.001 else f"{c['fdr_q_value']:.3f}",
        ])
    _add_styled_table(
        doc,
        headers=["Continuous Feature", "Leavers Med (IQR)", "Active Med (IQR)", "Cliff's Delta", "BH-FDR q"],
        rows=cont_rows,
        col_widths=[2.1, 1.45, 1.45, 1.15, 0.85],
        right_align_cols={1, 2, 3, 4},
    )

    _add_sub_heading(doc, "4.2 High-Risk Categorical Subgroups (Wilson 95% CIs & BH-FDR)")
    srep = cat_sub["job_role"]["Sales Representative"]
    lab = cat_sub["job_role"]["Laboratory Technician"]
    rdir = cat_sub["job_role"]["Research Director"]
    jl1 = cat_sub["job_level"]["1"]
    jl4 = cat_sub["job_level"]["4"]
    so0 = cat_sub["stock_option_level"]["0"]
    so1 = cat_sub["stock_option_level"]["1"]
    sing = cat_sub["marital_status"]["Single"]
    trav = cat_sub["business_travel"]["Travel_Frequently"]

    _add_bullet(
        doc,
        "Overtime & Entry-Level Compounding: ",
        f"Overtime alone nearly triples attrition ({_fmt_pct(ot_yes['attrition_rate'])} vs. {_fmt_pct(ot_no['attrition_rate'])}, Cramer's V = {cat['over_time']['cramers_v']:.3f}). In interaction cells (n >= 30), JobLevel 1 + OverTime=Yes (n={l1_ot_yes['n']}) reaches {_fmt_pct(l1_ot_yes['attrition_rate'])}, and Tenure 0-1 yrs + OverTime=Yes (n={early_ot_yes['n']}) hits {_fmt_pct(early_ot_yes['attrition_rate'])}.",
    )
    _add_bullet(
        doc,
        "Job Role & Compensation Tier Disparity: ",
        f"Sales Representatives suffer {_fmt_pct(srep['attrition_rate'])} attrition (95% CI [{_fmt_pct(srep['wilson_ci_low'])}, {_fmt_pct(srep['wilson_ci_high'])}], n={srep['n']}), followed by Laboratory Technicians at {_fmt_pct(lab['attrition_rate'])} (n={lab['n']}), versus {_fmt_pct(rdir['attrition_rate'])} for Research Directors (q = {cat['job_role']['fdr_q_value']:.2e}). JobLevel 1 ({_fmt_pct(jl1['attrition_rate'])}) runs {jl1['relative_risk_vs_ref']:.2f}x higher than JobLevel 4 ({_fmt_pct(jl4['attrition_rate'])}, q = {cat['job_level']['fdr_q_value']:.2e}).",
    )
    _add_bullet(
        doc,
        "Equity, Travel & Demographics: ",
        f"Zero stock options (Level 0, n={so0['n']}) carry {_fmt_pct(so0['attrition_rate'])} attrition vs. {_fmt_pct(so1['attrition_rate'])} at Level 1 (q = {cat['stock_option_level']['fdr_q_value']:.2e}). Frequent travel ({_fmt_pct(trav['attrition_rate'])}, q = {cat['business_travel']['fdr_q_value']:.2e}) and Single status ({_fmt_pct(sing['attrition_rate'])}, q = {cat['marital_status']['fdr_q_value']:.2e}) also elevate risk. Gender (17.01% M vs. 14.80% F, q = {cat['gender']['fdr_q_value']:.3f}) and PercentSalaryHike (q = {cont['percent_salary_hike']['fdr_q_value']:.3f}) are NOT statistically significant.",
    )

    _add_sub_heading(doc, "4.3 Kitagawa Mix-Shift, Kaplan-Meier Survival & VIF-Clean Logistic Regression")
    kit_ot = kit["over_time_by_job_level"]
    _add_bullet(
        doc,
        "Kitagawa Confounding Decomposition (No Simpson's Reversal, Strong Suppression): ",
        f"Comparing Sales ({_fmt_pct(kit_dept['agg_period_1'])}) vs. R&D ({_fmt_pct(kit_dept['agg_period_0'])}) across JobLevel, the +6.79 pp aggregate gap equals {_fmt_pp(kit_dept['pure_rate_effect'])} pure rate effect + {_fmt_pp(kit_dept['mix_shift_effect'])} mix-shift effect. Because R&D employs far more JobLevel 1 staff (45.2% vs. 17.0% in Sales), compositional mix masks nearly half of Sales' higher attrition across every seniority tier. By contrast, OverTime's +20.09 pp gap is 99.3% pure rate effect ({_fmt_pp(kit_ot['pure_rate_effect'])}) and {_fmt_pp(kit_ot['mix_shift_effect'])} mix-shift.",
    )
    _add_bullet(
        doc,
        "Kaplan-Meier Survival (Snapshot Censoring Caveat): ",
        f"Treating active tenure as right-censored at snapshot date, 5-year estimated retention drops from {_fmt_pct(km_ot_no_5y)} (OverTime=No) to {_fmt_pct(km_ot_yes_5y)} (OverTime=Yes; Log-Rank chi2 = {surv['by_over_time']['logrank_test']['test_statistic']:.2f}, p = {surv['by_over_time']['logrank_test']['p_value']:.2e}). JobLevel (Log-Rank chi2 = {surv['by_job_level']['multivariate_logrank_test']['test_statistic']:.2f}, p = {surv['by_job_level']['multivariate_logrank_test']['p_value']:.2e}) and StockOptionLevel (chi2 = {surv['by_stock_option_level']['multivariate_logrank_test']['test_statistic']:.2f}, p = {surv['by_stock_option_level']['multivariate_logrank_test']['p_value']:.2e}) also separate retention curves sharply.",
    )
    _add_bullet(
        doc,
        "VIF-Clean Multivariate HC3 Logit Model: ",
        f"Iterative VIF pruning removed JobLevel (VIF = {mv['vif_analysis']['pruned_features'][0]['vif_at_removal']:.2f}), leaving {len(hc3['coefficients'])} features with max VIF = {mv['vif_analysis']['max_final_vif']:.3f}. The model achieves McFadden pseudo-R2 = {hc3['pseudo_r2_mcfadden']:.4f} and 5-fold CV ROC-AUC = {cv['roc_auc_mean']:.4f} (PR-AUC = {cv['pr_auc_mean']:.4f}). Independent risk multipliers (OR > 1): OverTime=Yes (OR = {logit['over_time_flag']['odds_ratio']:.2f}), Travel_Frequently (OR = {logit['is_travel_frequently']['odds_ratio']:.2f}), Single (OR = {logit['is_single']['odds_ratio']:.2f}), Sales Dept (OR = {logit['is_sales_dept']['odds_ratio']:.2f}), and YearsSinceLastPromotion (+1 SD, OR = {logit['years_since_last_promotion']['odds_ratio']:.2f}). Protective predictors (OR < 1): MonthlyIncome (OR = {logit['monthly_income']['odds_ratio']:.2f}), YearsWithCurrManager (OR = {logit['years_with_curr_manager']['odds_ratio']:.2f}), and JobSatisfaction (OR = {logit['job_satisfaction']['odds_ratio']:.2f}).",
    )

    # 5. Financial Exposure Scenario Table
    _add_section_heading(doc, "5. Financial Exposure Scenario Analysis (Assumed Benchmarks)")
    p_fin_note = doc.add_paragraph()
    r_fn = p_fin_note.add_run(
        "IMPORTANT ACCOUNTING BOUNDARY: IBM HR records contain base MonthlyIncome only—not actual separation, "
        "recruiting, onboarding, or lost-productivity accounting ledger entries. All dollar figures below apply "
        "assumed SHRM/Gallup replacement cost multipliers (0.5x Low, 1.0x Mid, 1.5x High of leaver annual_income) "
        "for CFO sensitivity budgeting."
    )
    r_fn.font.name = FONT_FAMILY
    r_fn.font.size = Pt(9.8)
    r_fn.font.bold = True
    r_fn.font.color.rgb = RGB_CRIMSON

    fin_rows = []
    for role, hc, lv, rate_pct, med_mo, low_u, mid_u, high_u in ctx["role_rows"]:
        fin_rows.append([
            role,
            f"{hc:,}",
            f"{lv:,}",
            f"{rate_pct:.2f}%",
            _fmt_usd(med_mo),
            _fmt_usd(low_u),
            _fmt_usd(mid_u),
            _fmt_usd(high_u),
        ])
    fin_rows.append([
        "TOTAL (All 9 Roles)",
        f"{total_n:,}",
        f"{leavers_n:,}",
        f"{attr_rate_pct:.2f}%",
        _fmt_usd(stats["distribution_forensics"]["monthly_income"]["overall"]["median"]),
        _fmt_usd(audit_gold["est_replacement_cost_low_0_5x_usd"]),
        _fmt_usd(audit_gold["est_replacement_cost_mid_1_0x_usd"]),
        _fmt_usd(audit_gold["est_replacement_cost_high_1_5x_usd"]),
    ])
    _add_styled_table(
        doc,
        headers=[
            "Job Role",
            "Staff",
            "Leavers",
            "Attr. %",
            "Med. Monthly",
            "Low (0.5x)",
            "Mid (1.0x)",
            "High (1.5x)",
        ],
        rows=fin_rows,
        col_widths=[1.7, 0.55, 0.6, 0.65, 0.85, 0.88, 0.88, 0.89],
        right_align_cols={1, 2, 3, 4, 5, 6, 7},
    )

    # 6. Visual Evidence Gallery
    _add_section_heading(doc, "6. Visual Diagnostics & Executive Chart Gallery")
    en_interpretations = [
        "Overtime, JobLevel 1, Single status, Frequent Travel, and StockOption 0 all exceed 24% attrition with Wilson 95% CIs strictly above the 16.12% baseline.",
        "Sales Representatives post the highest percentage rate (39.76%), whereas Sales Executives generate the largest modeled replacement exposure ($5,122,476 at 1.0x benchmark) due to higher median pay and 57 departures.",
        "Leavers earn $2,002 less per month at the median ($3,202 vs. $5,204) and depart at half the median tenure (3.0 vs. 6.0 years).",
        "Snapshot KM curves diverge immediately in Year 1 and widen to a 16.1 pp retention gap at Year 5 (75.88% vs. 92.01%, Log-Rank p = 1.58e-19).",
        "Kitagawa confirms R&D's entry-heavy mix masks Sales' +12.84 pp within-level rate gap, while OverTime=Yes stays the #1 adjusted predictor (OR = 6.17).",
        "Combining OverTime=Yes with JobLevel 1 (n=156) or Tenure 0-1 yrs (n=69) pushes observed attrition above 50% (52.56% and 55.07%).",
    ]
    for (fname, cap_en, _), interp in zip(FIGURE_SPECS, en_interpretations, strict=True):
        _add_figure(doc, figures_dir / fname, cap_en, interp)

    # 7. 90-Day Action Roadmap & Holdout / MDE Measurement Design
    _add_section_heading(doc, "7. 90-Day Action Roadmap & Experimental Measurement Design")
    p_road = doc.add_paragraph(
        f"Because clustering analysis revealed a continuous seniority/pay gradient (k=2 Bootstrap ARI = {stats['workforce_segmentation']['k_evaluations'][0]['bootstrap_ari_mean']:.3f}, Silhouette = {stats['workforce_segmentation']['k_evaluations'][0]['silhouette']:.3f}), operational interventions target explicit rule-based risk segments rather than latent clusters. "
        + pilot["recommended_design"]
    )
    p_road.paragraph_format.space_after = Pt(6)

    roadmap_rows = [
        [
            "Days 1–30: Overtime Cap & Workload Rebalancing Pilot",
            "COO & BU Ops Leads",
            "OverTime=Yes & JobLevel 1 (n=156, 52.6% base); expand to All OverTime=Yes (n=416, 30.5%)",
            "Weekly OT hours <= 5h; 6-mo attrition rate",
            "15% control holdout in L1+OT yields 30.0 pp MDE; 50/50 split across n=416 (n=208/arm) gives 11.8 pp MDE (feasible for 40% rel. cut = 384 total)",
        ],
        [
            "Days 15–45: Sales Executive & Sales Rep Retention Sprint",
            "CRO / VP Sales & Total Rewards",
            "Sales Dept (n=446; Sales Exec $5.12M Mid risk + Sales Rep 39.8% rate)",
            "Quarterly Sales attrition; quota/travel load; OTE fairness",
            "Stepped-wedge rollout across Sales territories/teams to detect 25–30% relative attrition drops (-7.6 to -9.2 pp) at 80% power",
        ],
        [
            "Days 30–60: First-Year Onboarding & Manager Coaching Gate",
            "CHRO & L&D / People Partners",
            "Tenure 0–1 yrs (n=215, 34.9% base; 55.1% if OverTime=Yes)",
            "90/180-day stay-interview completion; Year-1 KM retention",
            "Randomized team-cohort assignment with manager check-in cadence & DiD comparison vs. prior-year baseline",
        ],
        [
            "Days 45–90: Promotion Stagnation & Equity/Pay Band Audit",
            "CFO & Compensation Committee",
            "StockOption=0 (n=631, 24.4%) & stalled L1/L2 top performers",
            "Promotion velocity; compa-ratio vs. JobLevel; L1->L2 mobility",
            "Track YearsSinceLastPromotion (OR=1.75) & MonthlyIncome (OR=0.59) parity; evaluate via quasi-experimental DiD",
        ],
    ]
    _add_styled_table(
        doc,
        headers=["90-Day Initiative", "Owner", "Target Segment", "Primary KPI", "Holdout / MDE Measurement Design"],
        rows=roadmap_rows,
        col_widths=[1.4, 1.0, 1.4, 1.2, 2.0],
    )

    _add_callout_box(
        doc,
        "CAUSAL & GOVERNANCE SIGN-OFF",
        [
            "All observational metrics above guide risk prioritization and pilot design; causal impact of compensation, overtime caps, or travel reductions must be validated through the randomized holdout or stepped-wedge pilot tracking above before full enterprise rollout.",
            f"Prepared by {AUTHOR_NAME} | Reconciled against Gold Star Schema & BH-FDR statistical outputs.",
        ],
        fill_hex=HEX_WARN_BG,
        border_hex=HEX_CRIMSON,
    )

    return doc


def _build_vietnamese_report(ctx: dict[str, Any], figures_dir: Path) -> Document:
    """Build the Vietnamese CEO / Board Executive Report in natural executive Vietnamese."""
    doc = Document()
    audit_gold = ctx["audit"]["gold"]["quality_gates"]["reconciliation"]
    audit_silver = ctx["audit"]["silver"]
    stats = ctx["stats"]
    cont = ctx["cont"]
    cat = ctx["cat"]
    cat_sub = ctx["cat_sub"]
    kit = ctx["kit"]
    logit = ctx["logit"]
    ot_jl = ctx["ot_jl"]
    ot_tb = ctx["ot_tb"]
    surv = stats["survival_analysis"]
    mv = stats["multivariate_modeling"]
    cv = mv["sklearn_stratified_5fold_cv"]
    hc3 = mv["statsmodels_logit_hc3"]

    total_n = int(audit_gold["gold_fact_rows"])
    leavers_n = int(audit_gold["gold_attritions"])
    active_n = int(audit_gold["active_headcount"])
    attr_rate_pct = float(audit_gold["attrition_rate_pct"])

    _configure_document(
        doc,
        title="Báo cáo Điều hành: Phân tích Nghỉ việc & Kế hoạch Giữ chân Nhân sự IBM (VI)",
        subject="Báo cáo CEO / HĐQT về Rủi ro Nghỉ việc, Nhiễu cơ cấu & Kịch bản Chi phí Thay thế",
        header_text=f"Báo cáo Điều hành Nhân sự IBM (N={total_n:,}) | {AUTHOR_NAME}",
        footer_left=f"Tác giả: {AUTHOR_NAME} | Đối soát 100% Gold Star Schema (N={total_n:,}, Nghỉ việc={leavers_n})",
    )

    _add_cover_page(
        doc,
        kicker="BÁO CÁO PHÂN TÍCH ĐIỀU HÀNH  |  CEO · CHRO · CFO · HỘI ĐỒNG QUẢN TRỊ",
        title="Chẩn đoán Rủi ro Nghỉ việc, Phân rã Nhiễu cơ cấu & Lộ trình Hành động 90 Ngày",
        subtitle=(
            "Kiến trúc Dữ liệu Medallion, Kiểm định Phi tham số (BH-FDR), Phân rã Kitagawa, "
            "Đường cong Giữ chân Kaplan-Meier & Mô hình Kịch bản Chi phí Thay thế"
        ),
        meta_rows=[
            ["Thông tin Quản trị", "Chi tiết Xác thực"],
            ["Tác giả & Kiến trúc sư Dữ liệu", AUTHOR_NAME],
            ["Phạm vi Dữ liệu", f"N = {total_n:,} nhân sự ({active_n:,} đang làm việc, {leavers_n} nghỉ việc = {attr_rate_pct:.2f}%)"],
            ["Nguồn Dữ liệu Chuẩn (SSOT)", "Gold Kimball Star Schema (data/gold/hr_analytics.duckdb)"],
            ["Chuẩn Kiểm định Thống kê", "Benjamini-Hochberg FDR (28 kiểm định), HC3 Logit, VIF < 5, ngưỡng n >= 30"],
            ["Lưu ý Kịch bản Tài chính", "Hệ số 0.5x / 1.0x / 1.5x lương năm theo chuẩn giả định SHRM/Gallup (không phải sổ kế toán)"],
            ["Ngày lập Báo cáo (UTC)", datetime.now(UTC).strftime("%Y-%m-%d")],
        ],
        disclaimer=(
            "Kỷ luật Phương pháp luận: Mọi phát hiện được rút ra từ lát cắt dữ liệu quan sát tại một thời điểm "
            "(N=1,470). Các mô hình (Mann-Whitney, Chi-Square, Hồi quy Logistic, Kaplan-Meier) xác lập mối liên hệ "
            "thống kê và phân tầng rủi ro — không đồng nghĩa quan hệ nhân quả nếu chưa qua thử nghiệm đối chứng "
            "ngẫu nhiên (RCT) hoặc Khác biệt trong Khác biệt (DiD)."
        ),
    )

    # 1. Tóm tắt Điều hành BLUF
    _add_section_heading(doc, "1. Tóm tắt Điều hành Cốt lõi (BLUF)")
    ot_yes = cat_sub["over_time"]["Yes"]
    ot_no = cat_sub["over_time"]["No"]
    l1_ot_yes = ot_jl[("Yes", "1")]
    early_ot_yes = ot_tb[("Yes", "0-1 yrs")]
    kit_dept = kit["department_by_job_level"]
    or_ot = logit["over_time_flag"]

    _add_callout_box(
        doc,
        "KẾT LUẬN TRỌNG TÂM DÀNH CHO CEO & BAN ĐIỀU HÀNH",
        [
            f"• Quy mô Rủi ro & Tác động Tài chính Giả định: Trong {total_n:,} nhân sự, có {leavers_n} người nghỉ việc ({attr_rate_pct:.2f}%), tương ứng quỹ lương cơ bản năm của nhóm nghỉ việc là {_fmt_usd(audit_gold['leaver_annual_income_sum_usd'])}. Áp dụng khung giả định chi phí thay thế SHRM/Gallup (0.5x / 1.0x / 1.5x lương năm), mức độ phơi nhiễm chi phí thay thế ước tính từ {_fmt_usd(audit_gold['est_replacement_cost_low_0_5x_usd'])} đến {_fmt_usd(audit_gold['est_replacement_cost_high_1_5x_usd'])} (Kịch bản Trung bình 1.0x = {_fmt_usd(audit_gold['est_replacement_cost_mid_1_0x_usd'])}).",
            f"• Tín hiệu Vận hành Mạnh nhất — Làm thêm giờ (OverTime): Nhóm làm thêm giờ (n={ot_yes['n']}) có tỷ lệ nghỉ việc {_fmt_pct(ot_yes['attrition_rate'])} (KTC Wilson 95%: [{_fmt_pct(ot_yes['wilson_ci_low'])}, {_fmt_pct(ot_yes['wilson_ci_high'])}]), cao gấp {ot_yes['relative_risk_vs_ref']:.2f} lần nhóm không làm thêm giờ ({_fmt_pct(ot_no['attrition_rate'])}; q = {cat['over_time']['fdr_q_value']:.2e}). Trong hồi quy đa biến đã lọc đa cộng tuyến, OverTime giữ vị trí yếu tố dự báo số 1 (OR = {or_ot['odds_ratio']:.2f}, KTC 95% [{or_ot['or_ci_low']:.2f}, {or_ot['or_ci_high']:.2f}]).",
            f"• Điểm nóng Kiệt sức Cộng hưởng: Khi làm thêm giờ đi kèm Cấp bậc 1 (JobLevel 1, n={l1_ot_yes['n']}), tỷ lệ nghỉ việc vọt lên {_fmt_pct(l1_ot_yes['attrition_rate'])}; khi kết hợp Thâm niên 0–1 năm (n={early_ot_yes['n']}), tỷ lệ chạm ngưỡng {_fmt_pct(early_ot_yes['attrition_rate'])}.",
            f"• Rủi ro Bị Che khuất tại Khối Kinh doanh (Phân rã Kitagawa): Tỷ lệ nghỉ việc gộp của Sales ({_fmt_pct(kit_dept['agg_period_1'])}) cao hơn R&D ({_fmt_pct(kit_dept['agg_period_0'])}) là {_fmt_pp(kit_dept['total_change'])}, nhưng hiệu ứng cơ cấu cấp bậc ({_fmt_pp(kit_dept['mix_shift_effect'])}) đã che lấp gần một nửa mức chênh lệch thuần thực tế ({_fmt_pp(kit_dept['pure_rate_effect'])}) ở mọi cấp bậc.",
            "• Hành động 90 Ngày: Triển khai thí điểm kiểm soát làm thêm giờ và hỗ trợ hội nhập cho nhóm Cấp bậc 1 làm thêm giờ (n=156) và khối Sales Executive (nhóm có rủi ro tài chính lớn nhất: $5,122,476 ở mức 1.0x), đi kèm nhóm đối chứng holdout để đo lường hiệu quả thực tế.",
        ],
    )

    # 2. Bảng Điểm KPI Điều hành
    _add_section_heading(doc, "2. Bảng điểm KPI Điều hành Đã Đối soát")
    inc_yes = stats["distribution_forensics"]["monthly_income"]["attrition_yes"]
    inc_no = stats["distribution_forensics"]["monthly_income"]["attrition_no"]
    ten_yes = stats["distribution_forensics"]["years_at_company"]["attrition_yes"]
    ten_no = stats["distribution_forensics"]["years_at_company"]["attrition_no"]
    km_ot_yes_5y = surv["by_over_time"]["groups"]["Yes"]["retention_at_years"]["5"]
    km_ot_no_5y = surv["by_over_time"]["groups"]["No"]["retention_at_years"]["5"]

    kpi_rows = [
        ["Tổng Quy mô Nhân sự", f"{total_n:,} nhân sự", "Đối soát 100%: Bronze = Silver = Gold Fact"],
        ["Nhân sự Đang làm việc", f"{active_n:,} nhân sự", "Chiếm 83.88% tổng quy mô"],
        ["Số lượng & Tỷ lệ Nghỉ việc", f"{leavers_n} người ({attr_rate_pct:.2f}%)", "Đường cơ sở toàn công ty"],
        ["Tổng Quỹ lương Tháng / Năm", f"{_fmt_usd(audit_gold['silver_monthly_income_sum_usd'])} / {_fmt_usd(audit_gold['silver_annual_income_sum_usd'])}", "Thước đo lương chuẩn: monthly_income"],
        ["Quỹ lương Năm Nhóm Nghỉ việc", _fmt_usd(audit_gold["leaver_annual_income_sum_usd"]), "Cơ sở tính kịch bản 1.0x"],
        ["Chi phí Thay thế Giả định (0.5x / 1.0x / 1.5x)", f"{_fmt_usd(audit_gold['est_replacement_cost_low_0_5x_usd'])} / {_fmt_usd(audit_gold['est_replacement_cost_mid_1_0x_usd'])} / {_fmt_usd(audit_gold['est_replacement_cost_high_1_5x_usd'])}", "Chuẩn tham chiếu giả định SHRM/Gallup (không phải sổ kế toán)"],
        ["Trung vị Thu nhập Tháng (Nghỉ vs. Ở lại)", f"{_fmt_usd(inc_yes['median'])} vs. {_fmt_usd(inc_no['median'])}", f"Chênh lệch -{_fmt_usd(abs(cont['monthly_income']['bootstrap_median_diff']['observed_diff']))}; Cliff's delta = {cont['monthly_income']['cliffs_delta']:.3f}"],
        ["Trung vị Thâm niên (Nghỉ vs. Ở lại)", f"{ten_yes['median']:.1f} năm vs. {ten_no['median']:.1f} năm", f"IQR: {ten_yes['iqr']:.1f} vs. {ten_no['iqr']:.1f} năm; Cliff's delta = {cont['years_at_company']['cliffs_delta']:.3f}"],
        ["Nghỉ việc theo Làm thêm giờ (Có vs. Không)", f"{_fmt_pct(ot_yes['attrition_rate'])} vs. {_fmt_pct(ot_no['attrition_rate'])}", f"+20.09 đpt; RR = {ot_yes['relative_risk_vs_ref']:.2f}x; q = {cat['over_time']['fdr_q_value']:.2e}"],
        ["Tỷ lệ Giữ chân KM 5 Năm (OT Có vs. Không)", f"{_fmt_pct(km_ot_yes_5y)} vs. {_fmt_pct(km_ot_no_5y)}", f"Log-Rank chi2 = {surv['by_over_time']['logrank_test']['test_statistic']:.2f}, p = {surv['by_over_time']['logrank_test']['p_value']:.2e}"],
        ["Hiệu năng Mô hình Đa biến (5-Fold CV)", f"ROC-AUC {cv['roc_auc_mean']:.4f} (SD {cv['roc_auc_std']:.4f})", f"PR-AUC = {cv['pr_auc_mean']:.4f}; Brier = {cv['brier_score_mean']:.4f}; McFadden R2 = {hc3['pseudo_r2_mcfadden']:.4f}"],
    ]
    _add_styled_table(
        doc,
        headers=["Chỉ số Điều hành (KPI)", "Giá trị Xác thực", "Ghi chú Kiểm toán & Thống kê"],
        rows=kpi_rows,
        col_widths=[2.5, 2.0, 2.5],
    )

    # 3. Kiểm toán Dữ liệu & Kỷ luật Phương pháp
    _add_section_heading(doc, "3. Kiểm toán Chất lượng Dữ liệu & Kỷ luật Phương pháp")
    rate_corr = audit_silver["synthetic_rate_trap_audit"]["correlations_with_monthly_income"]
    _add_bullet(
        doc,
        "Đối soát Toàn vẹn Medallion & Không Dữ liệu Định danh (PII): ",
        f"Dữ liệu Bronze ({total_n:,} dòng), Silver ({total_n:,} dòng, 0 giá trị thiếu, 0 trùng mã nhân viên) và Gold Star Schema (5 bảng chiều có dòng Sentinel sk = -1 và 0 khóa ngoại mồ côi) khớp tuyệt đối về tổng nhân sự, số người nghỉ việc ({leavers_n}) và tổng quỹ lương tháng ({_fmt_usd(audit_gold['gold_monthly_income_sum_usd'])}).",
    )
    _add_bullet(
        doc,
        "Bẫy Dữ liệu Tổng hợp & Biến Hằng số: ",
        f"Ba cột không biến thiên (EmployeeCount=1, Over18='Y', StandardHours=80) đã bị loại khỏi mô hình hóa. Kiểm định tương quan chứng minh MonthlyIncome là thước đo thu nhập chuẩn duy nhất (r = {rate_corr['job_level']:.4f} với JobLevel, r = {rate_corr['total_working_years']:.4f} với TotalWorkingYears), trong khi DailyRate (r = {rate_corr['daily_rate']:.4f}), HourlyRate (r = {rate_corr['hourly_rate']:.4f}) và MonthlyRate (r = {rate_corr['monthly_rate']:.4f}) là nhiễu tổng hợp.",
    )
    _add_bullet(
        doc,
        "Kiểm soát Sai số Đa kiểm định (BH-FDR): ",
        f"Do thu nhập và thâm niên lệch phải rõ rệt (độ lệch MonthlyIncome = {stats['distribution_forensics']['monthly_income']['overall']['skewness']:.2f}, 118 ngoại lai MAD), báo cáo dùng Trung vị/IQR, Mann-Whitney U, Cliff's Delta, Chi-Square, KTC Wilson 95% và hiệu chỉnh Benjamini-Hochberg FDR cho toàn bộ {stats['hypothesis_testing']['fdr_summary']['total_tests']} kiểm định ({stats['hypothesis_testing']['fdr_summary']['significant_count']} chỉ số có ý nghĩa ở ngưỡng q < 0.05).",
    )

    # 4. Phân tích Điểm đau Định lượng
    _add_section_heading(doc, "4. Phân tích Điểm đau Định lượng & Mô hình Đa biến")
    _add_sub_heading(doc, "4.1 Chênh lệch Phân phối Cốt lõi (Trung vị / IQR & Cliff's Delta)")
    cont_rows = []
    for feat_key, label in [
        ("total_working_years", "Tổng năm kinh nghiệm (năm)"),
        ("monthly_income", "Thu nhập tháng (USD)"),
        ("years_at_company", "Thâm niên tại công ty (năm)"),
        ("years_in_current_role", "Số năm ở vị trí hiện tại (năm)"),
        ("years_with_curr_manager", "Số năm cùng quản lý hiện tại"),
        ("age", "Độ tuổi (năm)"),
        ("distance_from_home", "Khoảng cách đi làm (dặm)"),
        ("percent_salary_hike", "% Tăng lương (Không ý nghĩa)"),
        ("hourly_rate", "Hourly Rate [Nhiễu, Không ý nghĩa]"),
    ]:
        c = cont[feat_key]
        is_usd = feat_key == "monthly_income"
        med_y = _fmt_usd(c["attrition_yes_median"]) if is_usd else f"{c['attrition_yes_median']:.1f}"
        iqr_y = _fmt_usd(c["attrition_yes_iqr"]) if is_usd else f"{c['attrition_yes_iqr']:.1f}"
        med_n = _fmt_usd(c["attrition_no_median"]) if is_usd else f"{c['attrition_no_median']:.1f}"
        iqr_n = _fmt_usd(c["attrition_no_iqr"]) if is_usd else f"{c['attrition_no_iqr']:.1f}"
        cont_rows.append([
            label,
            f"{med_y} (IQR {iqr_y})",
            f"{med_n} (IQR {iqr_n})",
            f"{c['cliffs_delta']:+.3f} ({c['effect_magnitude']})",
            f"{c['fdr_q_value']:.2e}" if c["fdr_q_value"] < 0.001 else f"{c['fdr_q_value']:.3f}",
        ])
    _add_styled_table(
        doc,
        headers=["Biến Liên tục", "Nghỉ việc: Med (IQR)", "Ở lại: Med (IQR)", "Cliff's Delta", "BH-FDR q"],
        rows=cont_rows,
        col_widths=[2.1, 1.45, 1.45, 1.15, 0.85],
        right_align_cols={1, 2, 3, 4},
    )

    _add_sub_heading(doc, "4.2 Phân khúc Rủi ro Cao theo Nhóm (KTC Wilson 95% & BH-FDR)")
    srep = cat_sub["job_role"]["Sales Representative"]
    lab = cat_sub["job_role"]["Laboratory Technician"]
    rdir = cat_sub["job_role"]["Research Director"]
    jl1 = cat_sub["job_level"]["1"]
    jl4 = cat_sub["job_level"]["4"]
    so0 = cat_sub["stock_option_level"]["0"]
    so1 = cat_sub["stock_option_level"]["1"]
    sing = cat_sub["marital_status"]["Single"]
    trav = cat_sub["business_travel"]["Travel_Frequently"]

    _add_bullet(
        doc,
        "Làm thêm giờ & Nhân sự Mới/Cấp bậc thấp: ",
        f"Làm thêm giờ đẩy tỷ lệ nghỉ việc lên {_fmt_pct(ot_yes['attrition_rate'])} so với {_fmt_pct(ot_no['attrition_rate'])} (Cramer's V = {cat['over_time']['cramers_v']:.3f}). Ở các ô tương tác đủ cỡ mẫu (n >= 30), JobLevel 1 + OverTime=Yes (n={l1_ot_yes['n']}) đạt {_fmt_pct(l1_ot_yes['attrition_rate'])}, còn Thâm niên 0–1 năm + OverTime=Yes (n={early_ot_yes['n']}) chạm {_fmt_pct(early_ot_yes['attrition_rate'])}.",
    )
    _add_bullet(
        doc,
        "Phân hóa Theo Vai trò & Cấp bậc: ",
        f"Sales Representative có tỷ lệ nghỉ việc cao nhất ({_fmt_pct(srep['attrition_rate'])}, KTC 95% [{_fmt_pct(srep['wilson_ci_low'])}, {_fmt_pct(srep['wilson_ci_high'])}], n={srep['n']}), kế đến là Laboratory Technician ({_fmt_pct(lab['attrition_rate'])}, n={lab['n']}), so với chỉ {_fmt_pct(rdir['attrition_rate'])} ở Research Director (q = {cat['job_role']['fdr_q_value']:.2e}). Cấp bậc 1 ({_fmt_pct(jl1['attrition_rate'])}) cao gấp {jl1['relative_risk_vs_ref']:.2f} lần Cấp bậc 4 ({_fmt_pct(jl4['attrition_rate'])}, q = {cat['job_level']['fdr_q_value']:.2e}).",
    )
    _add_bullet(
        doc,
        "Quyền chọn Cổ phiếu, Công tác & Các yếu tố Không ý nghĩa: ",
        f"Nhóm không có quyền chọn cổ phiếu (Mức 0, n={so0['n']}) nghỉ việc tới {_fmt_pct(so0['attrition_rate'])} so với {_fmt_pct(so1['attrition_rate'])} ở Mức 1 (q = {cat['stock_option_level']['fdr_q_value']:.2e}). Công tác thường xuyên ({_fmt_pct(trav['attrition_rate'])}) và tình trạng Độc thân ({_fmt_pct(sing['attrition_rate'])}) cũng làm tăng rủi ro. Ngược lại, Giới tính (Nam 17.01% vs. Nữ 14.80%, q = {cat['gender']['fdr_q_value']:.3f}) và % Tăng lương (q = {cont['percent_salary_hike']['fdr_q_value']:.3f}) KHÔNG có ý nghĩa thống kê.",
    )

    _add_sub_heading(doc, "4.3 Phân rã Kitagawa, Sinh tồn Kaplan-Meier & Hồi quy Logistic Đa biến")
    kit_ot = kit["over_time_by_job_level"]
    _add_bullet(
        doc,
        "Phân rã Nhiễu Cơ cấu Kitagawa (Hiệu ứng Che khuất): ",
        f"Khi so sánh Sales ({_fmt_pct(kit_dept['agg_period_1'])}) và R&D ({_fmt_pct(kit_dept['agg_period_0'])}) theo JobLevel, chênh lệch gộp +6.79 điểm phần trăm (đpt) gồm {_fmt_pp(kit_dept['pure_rate_effect'])} hiệu ứng tỷ lệ thuần và {_fmt_pp(kit_dept['mix_shift_effect'])} hiệu ứng cơ cấu. Do R&D có tỷ trọng nhân viên Cấp bậc 1 cao hơn hẳn (45.2% vs. 17.0% ở Sales), cơ cấu cấp bậc đã che khuất gần 50% mức chênh lệch thực chất của Sales. Ngược lại, chênh lệch +20.09 đpt của OverTime có tới 99.3% là hiệu ứng tỷ lệ thuần ({_fmt_pp(kit_ot['pure_rate_effect'])}).",
    )
    _add_bullet(
        doc,
        "Phân tích Giữ chân Kaplan-Meier (Lưu ý Cắt ngang): ",
        f"Trên dữ liệu cắt ngang (nhân sự đang làm việc được kiểm duyệt phải tại thâm niên hiện tại), xác suất giữ chân mốc 5 năm giảm từ {_fmt_pct(km_ot_no_5y)} (Không OT) xuống {_fmt_pct(km_ot_yes_5y)} (Có OT; Log-Rank chi2 = {surv['by_over_time']['logrank_test']['test_statistic']:.2f}, p = {surv['by_over_time']['logrank_test']['p_value']:.2e}). JobLevel (chi2 = {surv['by_job_level']['multivariate_logrank_test']['test_statistic']:.2f}) và StockOptionLevel (chi2 = {surv['by_stock_option_level']['multivariate_logrank_test']['test_statistic']:.2f}) cũng tách biệt đường cong giữ chân rất rõ.",
    )
    _add_bullet(
        doc,
        "Mô hình Hồi quy Logistic Đa biến (VIF < 5, Sai số chuẩn HC3): ",
        f"Sau khi loại bỏ JobLevel (VIF = {mv['vif_analysis']['pruned_features'][0]['vif_at_removal']:.2f}), mô hình 22 biến đạt max VIF = {mv['vif_analysis']['max_final_vif']:.3f}, McFadden pseudo-R2 = {hc3['pseudo_r2_mcfadden']:.4f}, và ROC-AUC kiểm chứng chéo 5-fold = {cv['roc_auc_mean']:.4f} (PR-AUC = {cv['pr_auc_mean']:.4f}). Các hệ số rủi ro độc lập hàng đầu: OverTime=Yes (OR = {logit['over_time_flag']['odds_ratio']:.2f}), Travel_Frequently (OR = {logit['is_travel_frequently']['odds_ratio']:.2f}), Độc thân (OR = {logit['is_single']['odds_ratio']:.2f}), Khối Sales (OR = {logit['is_sales_dept']['odds_ratio']:.2f}), và Số năm chưa thăng chức (+1 SD, OR = {logit['years_since_last_promotion']['odds_ratio']:.2f}). Các yếu tố bảo vệ (OR < 1): MonthlyIncome (OR = {logit['monthly_income']['odds_ratio']:.2f}), Thâm niên với Quản lý (OR = {logit['years_with_curr_manager']['odds_ratio']:.2f}) và Mức độ hài lòng công việc (OR = {logit['job_satisfaction']['odds_ratio']:.2f}).",
    )

    # 5. Bảng Kịch bản Chi phí Thay thế
    _add_section_heading(doc, "5. Kịch bản Phơi nhiễm Chi phí Thay thế (Theo Chuẩn Giả định)")
    p_fin_note = doc.add_paragraph()
    r_fn = p_fin_note.add_run(
        "RANH GIỚI KẾ TOÁN QUAN TRỌNG: Dữ liệu IBM HR chỉ ghi nhận lương tháng cơ bản (MonthlyIncome), "
        "không chứa chi phí tuyển dụng, đào tạo hay tổn thất năng suất thực tế trên sổ cái. Mọi con số USD dưới đây "
        "là kịch bản mô phỏng theo chuẩn tham chiếu SHRM/Gallup (0.5x Thấp, 1.0x Trung bình, 1.5x Cao trên tổng lương năm nhóm nghỉ việc) "
        "nhằm phục vụ lập ngân sách nhạy cảm cho CFO."
    )
    r_fn.font.name = FONT_FAMILY
    r_fn.font.size = Pt(9.8)
    r_fn.font.bold = True
    r_fn.font.color.rgb = RGB_CRIMSON

    fin_rows = []
    for role, hc, lv, rate_pct, med_mo, low_u, mid_u, high_u in ctx["role_rows"]:
        fin_rows.append([
            role,
            f"{hc:,}",
            f"{lv:,}",
            f"{rate_pct:.2f}%",
            _fmt_usd(med_mo),
            _fmt_usd(low_u),
            _fmt_usd(mid_u),
            _fmt_usd(high_u),
        ])
    fin_rows.append([
        "TỔNG CỘNG (9 Vai trò)",
        f"{total_n:,}",
        f"{leavers_n:,}",
        f"{attr_rate_pct:.2f}%",
        _fmt_usd(stats["distribution_forensics"]["monthly_income"]["overall"]["median"]),
        _fmt_usd(audit_gold["est_replacement_cost_low_0_5x_usd"]),
        _fmt_usd(audit_gold["est_replacement_cost_mid_1_0x_usd"]),
        _fmt_usd(audit_gold["est_replacement_cost_high_1_5x_usd"]),
    ])
    _add_styled_table(
        doc,
        headers=[
            "Vai trò Công việc",
            "Tổng NV",
            "Nghỉ việc",
            "Tỷ lệ %",
            "TV Lương/th",
            "Thấp (0.5x)",
            "TB (1.0x)",
            "Cao (1.5x)",
        ],
        rows=fin_rows,
        col_widths=[1.7, 0.55, 0.6, 0.65, 0.85, 0.88, 0.88, 0.89],
        right_align_cols={1, 2, 3, 4, 5, 6, 7},
    )

    # 6. Biểu đồ Trực quan
    _add_section_heading(doc, "6. Hệ thống Biểu đồ Chẩn đoán Điều hành")
    vi_interpretations = [
        "OverTime, Cấp bậc 1, Độc thân, Công tác thường xuyên và Không có cổ phiếu (Mức 0) đều vượt 24% nghỉ việc với KTC Wilson 95% nằm hẳn trên ngưỡng 16.12%.",
        "Sales Representative dẫn đầu về tỷ lệ % (39.76%), nhưng Sales Executive mới là tâm điểm rủi ro tài chính ($5,122,476 ở mức chuẩn 1.0x) do quỹ lương cao và 57 ca nghỉ việc.",
        "Nhóm nghỉ việc có trung vị thu nhập thấp hơn $2,002/tháng ($3,202 vs. $5,204) và thâm niên chỉ bằng một nửa nhóm ở lại (3.0 vs. 6.0 năm).",
        "Đường cong KM tách biệt ngay từ năm đầu và giãn rộng thành khoảng cách 16.1 đpt ở năm thứ 5 (75.88% vs. 92.01%, Log-Rank p = 1.58e-19).",
        "Kitagawa xác nhận cơ cấu cấp bậc ở R&D che lấp mức chênh lệch thuần +12.84 đpt của Sales; OverTime=Yes giữ vững OR = 6.17 sau hiệu chỉnh đa biến.",
        "Khi Làm thêm giờ kết hợp Cấp bậc 1 (n=156) hoặc Thâm niên 0–1 năm (n=69), tỷ lệ nghỉ việc vượt ngưỡng 50% (lần lượt là 52.56% và 55.07%).",
    ]
    for (fname, _, cap_vi), interp in zip(FIGURE_SPECS, vi_interpretations, strict=True):
        _add_figure(doc, figures_dir / fname, cap_vi, interp)

    # 7. Lộ trình Hành động 90 Ngày
    _add_section_heading(doc, "7. Lộ trình Hành động 90 Ngày & Thiết kế Đo lường Holdout/MDE")
    p_road = doc.add_paragraph(
        f"Phân tích phân cụm cho thấy nhân sự phân bố liên tục theo thâm niên/thu nhập (k=2 Bootstrap ARI = {stats['workforce_segmentation']['k_evaluations'][0]['bootstrap_ari_mean']:.3f}, Silhouette = {stats['workforce_segmentation']['k_evaluations'][0]['silhouette']:.3f}) thay vì tách thành các cụm rời rạc. Do đó, can thiệp vận hành cần nhắm trực tiếp vào các phân khúc quy tắc rủi ro cao:"
    )
    p_road.paragraph_format.space_after = Pt(6)

    roadmap_rows = [
        [
            "Ngày 1–30: Thí điểm Giới hạn Làm thêm giờ & Điều phối Tải",
            "COO & Giám đốc Vận hành",
            "OverTime=Yes & JobLevel 1 (n=156, 52.6%); mở rộng toàn bộ OverTime=Yes (n=416, 30.5%)",
            "Giờ OT tuần <= 5h; tỷ lệ nghỉ việc 6 tháng",
            "Nhóm đối chứng 15% ở L1+OT đạt MDE 30.0 đpt; chia 50/50 trên n=416 (208/nhánh) đạt MDE 11.8 đpt (đủ lực phát hiện mức giảm 40% cần 384 người)",
        ],
        [
            "Ngày 15–45: Rà soát Chính sách Giữ chân Khối Sales",
            "CRO / Giám đốc Sales & C&B",
            "Khối Sales (n=446; Sales Exec $5.12M mức 1.0x + Sales Rep 39.8%)",
            "Tỷ lệ nghỉ việc theo quý; tần suất công tác; cấu trúc OTE",
            "Triển khai cuốn chiếu (stepped-wedge) theo vùng/nhóm để phát hiện mức giảm 25–30% (-7.6 đến -9.2 đpt) ở độ mạnh thống kê 80%",
        ],
        [
            "Ngày 30–60: Cổng Hội nhập Năm đầu & Kèm cặp Quản lý",
            "CHRO & Bộ phận Đào tạo (L&D)",
            "Thâm niên 0–1 năm (n=215, 34.9%; 55.1% nếu có OT)",
            "Tỷ lệ phỏng vấn giữ chân ngày 90/180; giữ chân KM năm 1",
            "Phân bổ ngẫu nhiên theo cụm nhóm quản lý kết hợp phân tích DiD so sánh với dữ liệu năm liền trước",
        ],
        [
            "Ngày 45–90: Rà soát Trì trệ Thăng tiến & Cổ phiếu Khuyến khích",
            "CFO & Hội đồng Lương thưởng",
            "Nhóm StockOption=0 (n=631, 24.4%) & nhân sự L1/L2 chậm thăng chức",
            "Tốc độ luân chuyển L1->L2; vị thế lương theo cấp bậc",
            "Theo dõi YearsSinceLastPromotion (OR=1.75) & MonthlyIncome (OR=0.59); đánh giá tác động bằng phương pháp DiD",
        ],
    ]
    _add_styled_table(
        doc,
        headers=["Hạng mục 90 Ngày", "Chủ trì", "Phân khúc Mục tiêu", "KPI Trọng tâm", "Thiết kế Đối chứng & Độ nhạy MDE"],
        rows=roadmap_rows,
        col_widths=[1.4, 1.0, 1.4, 1.2, 2.0],
    )

    _add_callout_box(
        doc,
        "CAM KẾT KHOA HỌC DỮ LIỆU & QUẢN TRỊ",
        [
            "Mọi chỉ số quan sát trong báo cáo đóng vai trò định hướng phân bổ nguồn lực và thiết kế thí điểm; hiệu quả nhân quả của cắt giảm làm thêm giờ hay điều chỉnh đãi ngộ phải được xác nhận qua thí điểm có nhóm đối chứng (holdout hoặc stepped-wedge) trước khi nhân rộng toàn doanh nghiệp.",
            f"Biên soạn bởi {AUTHOR_NAME} | Đối soát toàn phần với Gold Star Schema & kiểm định BH-FDR.",
        ],
        fill_hex=HEX_WARN_BG,
        border_hex=HEX_CRIMSON,
    )

    return doc


def generate_executive_reports(
    audit_path: Path | str = DEFAULT_AUDIT_PATH,
    stats_path: Path | str = DEFAULT_STATS_PATH,
    duckdb_path: Path | str = DEFAULT_DUCKDB_PATH,
    figures_dir: Path | str = DEFAULT_FIGURES_DIR,
    reports_dir: Path | str = DEFAULT_REPORTS_DIR,
) -> dict[str, Path]:
    """Generate both English and Vietnamese Executive DOCX reports.

    Returns a dictionary mapping ``{"en": Path, "vi": Path}`` to the written files.
    """
    audit_p = Path(audit_path)
    stats_p = Path(stats_path)
    duck_p = Path(duckdb_path)
    fig_p = Path(figures_dir)
    rep_p = Path(reports_dir)

    ctx = _load_reconciled_context(audit_p, stats_p, duck_p)

    doc_en = _build_english_report(ctx, fig_p)
    en_out = _save_docx_safely(doc_en, rep_p / "IBM_HR_Attrition_Executive_Report_EN.docx")

    doc_vi = _build_vietnamese_report(ctx, fig_p)
    vi_out = _save_docx_safely(doc_vi, rep_p / "IBM_HR_Attrition_Executive_Report_CEO.docx")

    return {"en": en_out, "vi": vi_out}


def main() -> None:
    """CLI entrypoint for generating bilingual executive DOCX reports."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    outputs = generate_executive_reports()
    print(f"Generated EN report: {outputs['en']} ({outputs['en'].stat().st_size:,} bytes)")
    print(f"Generated VI report: {outputs['vi']} ({outputs['vi'].stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
