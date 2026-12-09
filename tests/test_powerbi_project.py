"""Automated QA checks for the Power BI (.pbip + TMDL + PBIR) project.

Author: Bùi Nhất Phong (bnphongdata)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PBI_ROOT = PROJECT_ROOT / "bi" / "powerbi_project"
SM_DIR = PBI_ROOT / "IBM_HR_Attrition_Executive.SemanticModel"
RPT_DIR = PBI_ROOT / "IBM_HR_Attrition_Executive.Report"


def _parse_tmdl_symbols() -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    cols: set[tuple[str, str]] = set()
    msrs: set[tuple[str, str]] = set()
    for tmdl_file in (SM_DIR / "definition" / "tables").glob("*.tmdl"):
        tbl_name = tmdl_file.stem
        for line in tmdl_file.read_text(encoding="utf-8").splitlines():
            m_col = re.match(r"^\tcolumn\s+(.+)$", line)
            if m_col:
                cols.add((tbl_name, m_col.group(1).strip().strip("'")))
            m_msr = re.match(r"^\tmeasure\s+([^=]+?)\s*=", line)
            if m_msr:
                msrs.add((tbl_name, m_msr.group(1).strip().strip("'")))
    return cols, msrs


def _collect_field_refs(
    obj: Any, cols: list[tuple[str, str]], msrs: list[tuple[str, str]]
) -> None:
    if isinstance(obj, dict):
        if "Column" in obj and isinstance(obj["Column"], dict):
            ent = obj["Column"].get("Expression", {}).get("SourceRef", {}).get("Entity")
            prop = obj["Column"].get("Property")
            if ent and prop:
                cols.append((ent, prop))
        if "Measure" in obj and isinstance(obj["Measure"], dict):
            ent = obj["Measure"].get("Expression", {}).get("SourceRef", {}).get("Entity")
            prop = obj["Measure"].get("Property")
            if ent and prop:
                msrs.append((ent, prop))
        for val in obj.values():
            _collect_field_refs(val, cols, msrs)
    elif isinstance(obj, list):
        for val in obj:
            _collect_field_refs(val, cols, msrs)


def test_powerbi_project_structure_and_csvs() -> None:
    """Verify .pbip, .pbism, .pbir, theme, 3 pages, and 6 portable Gold CSVs exist."""
    assert (PBI_ROOT / "IBM_HR_Attrition_Executive.pbip").exists()
    assert (SM_DIR / "definition.pbism").exists()
    assert (RPT_DIR / "definition.pbir").exists()
    assert (RPT_DIR / "StaticResources" / "RegisteredResources" / "ExecutiveTheme.json").exists()
    assert (RPT_DIR / "definition" / "version.json").exists()
    assert (RPT_DIR / "definition" / "report.json").exists()

    pages_meta = json.loads(
        (RPT_DIR / "definition" / "pages" / "pages.json").read_text(encoding="utf-8")
    )
    assert pages_meta["pageOrder"] == [
        "p1_overview",
        "p2_drivers_equity",
        "p3_scorecard_scenarios",
    ]

    expected_csvs = {
        "dim_date.csv",
        "dim_department.csv",
        "dim_education.csv",
        "dim_employee.csv",
        "dim_job_role.csv",
        "fact_employee_attrition.csv",
    }
    actual_csvs = {p.name for p in (PBI_ROOT / "data").glob("*.csv")}
    assert expected_csvs.issubset(actual_csvs)

    tmdl_names = [p.stem for p in (SM_DIR / "definition" / "tables").glob("*.tmdl")]
    assert not any(
        n.startswith(("DateTableTemplate_", "LocalDateTable_")) for n in tmdl_names
    ), f"Auto Date/Time tables found (violates Law #1): {tmdl_names}"


def test_pbir_visuals_tmdl_bindings_and_viewport() -> None:
    """Verify every PBIR visual fits 1280x720, avoids nested $schema, and binds to TMDL."""
    tmdl_cols, tmdl_msrs = _parse_tmdl_symbols()
    assert len(tmdl_cols) >= 70
    assert len(tmdl_msrs) >= 50

    # Tabular / Power BI forbids measure & column sharing a case-insensitive name in the same table
    cols_lower = {(t, c.lower()) for t, c in tmdl_cols}
    msrs_lower = {(t, m.lower()) for t, m in tmdl_msrs}
    collisions = cols_lower & msrs_lower
    assert not collisions, f"Measure vs Column name collision(s) in TMDL: {collisions}"

    visual_files = list(
        (RPT_DIR / "definition" / "pages").glob("*/visuals/*/visual.json")
    )
    assert len(visual_files) >= 30

    allowed_visual_types = {
        "textbox",
        "slicer",
        "card",
        "columnChart",
        "barChart",
        "clusteredColumnChart",
        "clusteredBarChart",
        "lineChart",
        "donutChart",
        "tableEx",
        "matrix",
    }

    for vpath in visual_files:
        data = json.loads(vpath.read_text(encoding="utf-8"))
        assert "$schema" not in data.get("visual", {}), f"Nested $schema in {vpath}"
        vtype = data.get("visual", {}).get("visualType")
        assert vtype in allowed_visual_types, f"Unsupported visualType '{vtype}' in {vpath}"
        pos = data["position"]
        assert pos["x"] >= 0 and pos["x"] + pos["width"] < 1280
        assert pos["y"] >= 0 and pos["y"] + pos["height"] < 720

        cols_ref: list[tuple[str, str]] = []
        msrs_ref: list[tuple[str, str]] = []
        _collect_field_refs(data, cols_ref, msrs_ref)
        for ent, prop in cols_ref:
            assert (ent, prop) in tmdl_cols, f"Unresolved Column ({ent}, {prop}) in {vpath}"
        for ent, prop in msrs_ref:
            assert (ent, prop) in tmdl_msrs, f"Unresolved Measure ({ent}, {prop}) in {vpath}"
