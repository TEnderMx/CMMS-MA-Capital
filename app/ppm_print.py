from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

from app.repositories import ToolkitRepository

MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
HEADERS = (
    "Floor",
    "Department",
    "Device Name",
    "Serial Number",
    "Asset Code",
    "Risk Level",
    "✓ Done",
    "Date",
    "Notes / Findings",
)


def create_monthly_checklist(
    repo: ToolkitRepository, year: int, month: int, path: Path
) -> Path:
    if not 1 <= month <= 12:
        raise ValueError("Select a valid month.")
    jobs = repo.list_ppm_jobs(branch="Capital", year=year, month=month)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Monthly Checklist"
    sheet.sheet_view.showGridLines = False
    sheet.merge_cells("A1:I1")
    sheet["A1"] = "Monthly PPM Checklist"
    sheet["A1"].font = Font(name="Arial", size=16, bold=True, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor="176B5B")
    sheet["A1"].alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 30
    sheet["A3"] = "Select Month:"
    sheet["B3"] = f"{MONTH_NAMES[month - 1]} {year}"
    sheet["D3"] = "Total Devices Due:"
    sheet["E3"] = len(jobs)
    for cell in ("A3", "D3"):
        sheet[cell].font = Font(name="Arial", size=10, bold=True)
    for cell in ("B3", "E3"):
        sheet[cell].font = Font(name="Arial", size=10, bold=True, color="176B5B")

    thin_gray = Side(style="thin", color="AAB4BE")
    for column, header in enumerate(HEADERS, 1):
        cell = sheet.cell(5, column, header)
        cell.font = Font(name="Arial", size=9, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="315B68")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(top=thin_gray, bottom=thin_gray)

    for row_number, job in enumerate(jobs, 6):
        values = (
            job["floor"] or "",
            job["dept"] or "",
            job["device"] or "",
            job["serial"] or "",
            job["asset_id"],
            job["risk_level"] or "",
            "",
            "",
            "",
        )
        for column, value in enumerate(values, 1):
            cell = sheet.cell(row_number, column, value)
            cell.font = Font(name="Arial", size=9)
            cell.alignment = Alignment(
                horizontal="center" if column in (6, 7, 8) else "left",
                vertical="center",
                wrap_text=True,
            )
            cell.border = Border(bottom=thin_gray)
        sheet.row_dimensions[row_number].height = 29

    widths = (10, 22, 34, 19, 20, 12, 12, 15, 34)
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "A6"
    sheet.auto_filter.ref = f"A5:I{max(5, 5 + len(jobs))}"
    sheet.print_area = f"A1:I{max(6, 5 + len(jobs))}"
    sheet.print_title_rows = "1:5"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_margins = PageMargins(left=0.25, right=0.25, top=0.35, bottom=0.35, header=0.15, footer=0.15)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)
    return path
