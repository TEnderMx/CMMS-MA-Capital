from __future__ import annotations

import re
import sqlite3
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.config import BRANCHES
from app.excel_import import _backup_connection

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover
    load_workbook = None

MONTHS = {
    month.lower(): index
    for index, month in enumerate(
        ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
        1,
    )
}
MONTHS.update({datetime(2000, number, 1).strftime("%B").lower(): number for number in range(1, 13)})
FIELD_ALIASES = {
    "device": ("device name", "device", "equipment name"),
    "device_ar": ("arabic name", "device ar"),
    "floor": ("floor",),
    "dept": ("department", "dept"),
    "serial": ("serial number", "serial", "serial no"),
    "asset_id": ("code", "asset code", "asset id", "asset number"),
    "mfr": ("manufacturer", "make", "mfr"),
    "model": ("model", "model number"),
    "supplier": ("supplier", "supplier name"),
    "warranty_end": ("warranty end", "warranty end date"),
    "last_cal": ("last calibration", "last cal"),
    "next_cal": ("next calibration", "next cal"),
    "criticality": ("risk level", "criticality"),
    "pm_freq": ("ppm (months)", "ppm months", "pm frequency", "ppm interval"),
    "scheduled_months": ("scheduled months", "months scheduled"),
    "site_engineer": ("responsible", "assigned to", "site engineer"),
}
DEVICE_FIELDS = tuple(field for field in FIELD_ALIASES if field != "scheduled_months")


class PPMImportError(ValueError):
    pass


@dataclass(frozen=True)
class PPMPlan:
    sheet: str
    year: int
    devices: list[dict[str, Any]]
    skipped: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class PPMImportPreview:
    sheet: str
    year: int
    branch: str
    rows_read: int
    devices_added: int
    devices_updated: int
    jobs_added: int
    jobs_existing: int
    skipped: int
    warnings: tuple[str, ...] = ()
    backup_path: Path | None = None

    @property
    def summary(self) -> str:
        summary = (
            f"Worksheet: {self.sheet}\n"
            f"Plan year: {self.year}\n"
            f"Branch: {self.branch}\n"
            f"Rows read: {self.rows_read}\n"
            f"New devices: {self.devices_added}\n"
            f"Existing devices to update: {self.devices_updated}\n"
            f"Scheduled visits to create: {self.jobs_added}\n"
            f"Existing scheduled visits to keep/update: {self.jobs_existing}\n"
            f"Skipped rows: {self.skipped}\n\n"
            "Existing inventory is merged; no devices or maintenance history are removed."
        )
        if self.warnings:
            summary += "\n\nWorkbook checks:\n" + "\n".join(f"• {warning}" for warning in self.warnings)
        return summary


def _clean_header(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().replace("_", " ").split())


def _value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.date().isoformat() if isinstance(value, datetime) else value.isoformat()
    return str(value).strip()


def _parse_months(value: str) -> list[int]:
    months: list[int] = []
    for name in re.split(r"[,;/|]+", value):
        normalized = name.strip().rstrip(".").lower()
        if not normalized:
            continue
        month = MONTHS.get(normalized)
        if month is None:
            month = next((number for key, number in MONTHS.items() if key.startswith(normalized)), None)
        if month is None:
            raise PPMImportError(f"Unrecognized scheduled month: '{name.strip()}'.")
        if month not in months:
            months.append(month)
    return months


def _plan_year(workbook: Any, fallback_year: int | None) -> int:
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 5), values_only=True):
            for value in row:
                match = re.search(r"\b(20\d{2})\b", str(value or ""))
                if match:
                    return int(match.group(1))
    if fallback_year is not None:
        return fallback_year
    raise PPMImportError("Could not determine the PPM plan year from the workbook.")


def _workbook_warnings(workbook: Any, devices: list[dict[str, Any]], year: int) -> list[str]:
    warnings: list[str] = []
    month_counts: dict[int, int] = {}
    for device in devices:
        for month in device["scheduled_months"]:
            month_counts[month] = month_counts.get(month, 0) + 1

    calendar = workbook["PPM Calender"] if "PPM Calender" in workbook.sheetnames else None
    if calendar is not None:
        header = None
        totals = None
        for row in calendar.iter_rows(values_only=True):
            if header is None and any(
                _clean_header(value).startswith("monthly workload summary") for value in row
            ):
                header = row
            if any(_clean_header(value) == "total devices due" for value in row):
                totals = row
        if header is not None and totals is not None:
            mismatches = []
            for index, value in enumerate(header):
                month = MONTHS.get(_clean_header(value))
                if month and index < len(totals) and isinstance(totals[index], (int, float)):
                    actual = month_counts.get(month, 0)
                    if int(totals[index]) != actual:
                        mismatches.append(f"{MONTH_NAMES[month - 1]}: calendar {int(totals[index])}, usable device rows {actual}")
            if mismatches:
                warnings.append(
                    f"PPM calendar totals do not match the importable schedule for {year} ({'; '.join(mismatches)})."
                )

    checklist = workbook["Monthly Checklist"] if "Monthly Checklist" in workbook.sheetnames else None
    if checklist is not None:
        selected_month = MONTHS.get(_clean_header(checklist.cell(3, 2).value))
        if selected_month:
            header_row = None
            asset_column = None
            for row_index in range(1, min(checklist.max_row, 20) + 1):
                values = [_clean_header(cell.value) for cell in checklist[row_index]]
                asset_column = next(
                    (index for index, value in enumerate(values) if value in {"asset code", "code", "asset id"}),
                    None,
                )
                if asset_column is not None:
                    header_row = row_index
                    break
            if header_row is not None and asset_column is not None:
                checklist_assets = {
                    str(checklist.cell(row_index, asset_column + 1).value).strip()
                    for row_index in range(header_row + 1, checklist.max_row + 1)
                    if checklist.cell(row_index, asset_column + 1).value
                }
                scheduled_assets = {
                    device["asset_id"]
                    for device in devices
                    if selected_month in device["scheduled_months"]
                }
                missing = sorted(scheduled_assets - checklist_assets)
                extra = sorted(checklist_assets - scheduled_assets)
                if missing or extra:
                    sample = []
                    if missing:
                        sample.append(
                            f"{len(missing)} scheduled device(s) absent from Monthly Checklist "
                            f"(e.g. {', '.join(missing[:3])})"
                        )
                    if extra:
                        sample.append(
                            f"{len(extra)} checklist device(s) not scheduled in that month "
                            f"(e.g. {', '.join(extra[:3])})"
                        )
                    warnings.append(
                        f"Monthly Checklist assignments for {MONTH_NAMES[selected_month - 1]} {year} differ from "
                        + "; ".join(sample)
                        + "."
                    )
    return warnings


MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def read_ppm_plan(path: Path, sheet_name: str = "Full PPM Schedule", fallback_year: int | None = None) -> PPMPlan:
    if load_workbook is None:
        raise PPMImportError("PPM import requires openpyxl. Install the application dependencies first.")
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise PPMImportError("Please select an .xlsx or .xlsm PPM plan.")
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise PPMImportError(f"Could not open the workbook: {exc}") from exc
    try:
        if sheet_name not in workbook.sheetnames:
            raise PPMImportError(f"Worksheet '{sheet_name}' was not found.")
        sheet = workbook[sheet_name]
        iterator = sheet.iter_rows(values_only=True)
        try:
            headers = list(next(iterator))
        except StopIteration as exc:
            raise PPMImportError(f"Worksheet '{sheet_name}' is empty.") from exc
        normalized = {_clean_header(value): index for index, value in enumerate(headers)}
        mapping = {
            field: next((normalized[alias] for alias in aliases if alias in normalized), None)
            for field, aliases in FIELD_ALIASES.items()
        }
        missing = {"device", "asset_id", "pm_freq", "scheduled_months"} - {
            field for field, index in mapping.items() if index is not None
        }
        if missing:
            raise PPMImportError("Missing required columns: " + ", ".join(sorted(missing)))

        devices: list[dict[str, Any]] = []
        seen: set[str] = set()
        skipped = 0
        skipped_reasons: dict[str, int] = {}
        rows_read = 0
        for values in iterator:
            if not any(value is not None for value in values):
                continue
            rows_read += 1
            raw = {
                field: _value(values[index] if index < len(values) else "")
                for field, index in mapping.items()
                if index is not None
            }
            asset_id = raw.get("asset_id", "").strip()
            device = raw.get("device", "").strip()
            if not asset_id:
                skipped += 1
                skipped_reasons["missing asset code"] = skipped_reasons.get("missing asset code", 0) + 1
                continue
            if not device:
                skipped += 1
                skipped_reasons["missing device name"] = skipped_reasons.get("missing device name", 0) + 1
                continue
            try:
                months = _parse_months(raw.get("scheduled_months", ""))
            except PPMImportError as exc:
                skipped += 1
                reason = str(exc)
                skipped_reasons[reason] = skipped_reasons.get(reason, 0) + 1
                continue
            try:
                interval = int(float(raw.get("pm_freq", "")))
            except ValueError:
                interval = 0
            if interval < 1:
                skipped += 1
                skipped_reasons["invalid PPM interval"] = skipped_reasons.get("invalid PPM interval", 0) + 1
                continue
            if not months:
                skipped += 1
                skipped_reasons["no scheduled months"] = skipped_reasons.get("no scheduled months", 0) + 1
                continue
            if asset_id in seen:
                skipped += 1
                skipped_reasons["duplicate asset code"] = skipped_reasons.get("duplicate asset code", 0) + 1
                continue
            seen.add(asset_id)
            record: dict[str, Any] = {
                field: raw.get(field, "")
                for field in DEVICE_FIELDS
            }
            record["asset_id"] = asset_id
            record["pm_freq"] = str(interval)
            record["scheduled_months"] = months
            record["interval_months"] = interval
            devices.append(record)
        if not devices:
            raise PPMImportError("No usable device rows were found in the selected worksheet.")
        year = _plan_year(workbook, fallback_year)
        warnings = [
            f"{count} schedule row(s) were skipped: {reason}."
            for reason, count in skipped_reasons.items()
        ]
        warnings.extend(_workbook_warnings(workbook, devices, year))
        return PPMPlan(sheet_name, year, devices, skipped, tuple(warnings))
    finally:
        workbook.close()


def preview_ppm_import(
    conn: sqlite3.Connection,
    path: Path,
    branch: str,
    sheet_name: str = "Full PPM Schedule",
) -> PPMImportPreview:
    if branch not in BRANCHES:
        raise PPMImportError("Select a valid target branch.")
    plan = read_ppm_plan(path, sheet_name)
    existing_devices = {
        row["asset_id"]: row
        for row in conn.execute("SELECT * FROM devices WHERE branch=?", (branch,))
    }
    existing_jobs = {
        (row["asset_id"], row["scheduled_month"])
        for row in conn.execute(
            "SELECT asset_id, scheduled_month FROM ppm_jobs WHERE branch=? AND plan_year=?",
            (branch, plan.year),
        )
    }
    devices_added = 0
    devices_updated = 0
    jobs_added = 0
    jobs_existing = 0
    for device in plan.devices:
        existing = existing_devices.get(device["asset_id"])
        if existing is None:
            devices_added += 1
        elif any(
            device.get(field) and str(existing[field] or "") != str(device[field])
            for field in DEVICE_FIELDS
        ):
            devices_updated += 1
        for month in device["scheduled_months"]:
            if (device["asset_id"], month) in existing_jobs:
                jobs_existing += 1
            else:
                jobs_added += 1
    return PPMImportPreview(
        sheet=plan.sheet,
        year=plan.year,
        branch=branch,
        rows_read=len(plan.devices) + plan.skipped,
        devices_added=devices_added,
        devices_updated=devices_updated,
        jobs_added=jobs_added,
        jobs_existing=jobs_existing,
        skipped=plan.skipped,
        warnings=plan.warnings,
    )


def apply_ppm_import(
    conn: sqlite3.Connection,
    path: Path,
    branch: str,
    sheet_name: str = "Full PPM Schedule",
    backup_dir: Path | None = None,
) -> PPMImportPreview:
    plan = read_ppm_plan(path, sheet_name)
    preview = preview_ppm_import(conn, path, branch, sheet_name)
    backup_path = None
    if backup_dir is not None:
        backup_path = backup_dir / f"biomedical_toolkit_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
        _backup_connection(conn, backup_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        for device in plan.devices:
            fields = ["branch", *DEVICE_FIELDS]
            values = [branch, *(device.get(field, "") for field in DEVICE_FIELDS)]
            insert_columns = ", ".join(fields)
            placeholders = ", ".join("?" for _ in fields)
            assignments = ", ".join(
                f"{field}=CASE WHEN excluded.{field} IS NOT NULL AND excluded.{field} != '' "
                f"THEN excluded.{field} ELSE devices.{field} END"
                for field in DEVICE_FIELDS
            )
            conn.execute(
                f"""INSERT INTO devices({insert_columns}) VALUES({placeholders})
                ON CONFLICT(branch, asset_id) DO UPDATE SET {assignments},
                updated_at=CURRENT_TIMESTAMP""",
                values,
            )
            conn.executemany(
                """INSERT INTO ppm_jobs(
                    branch, asset_id, serial, plan_year, scheduled_month, risk_level,
                    interval_months, assigned_to
                ) VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(branch, asset_id, plan_year, scheduled_month) DO UPDATE SET
                    serial=CASE WHEN excluded.serial IS NOT NULL AND excluded.serial != ''
                        THEN excluded.serial ELSE ppm_jobs.serial END,
                    risk_level=excluded.risk_level,
                    interval_months=excluded.interval_months,
                    assigned_to=excluded.assigned_to,
                    status=CASE WHEN ppm_jobs.status='Completed' THEN ppm_jobs.status ELSE 'Scheduled' END,
                    updated_at=CURRENT_TIMESTAMP""",
                [
                    (
                        branch,
                        device["asset_id"],
                        device.get("serial", ""),
                        plan.year,
                        month,
                        device.get("criticality", ""),
                        device["interval_months"],
                        device.get("site_engineer", ""),
                    )
                    for month in device["scheduled_months"]
                ],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return PPMImportPreview(
        sheet=preview.sheet,
        year=preview.year,
        branch=preview.branch,
        rows_read=preview.rows_read,
        devices_added=preview.devices_added,
        devices_updated=preview.devices_updated,
        jobs_added=preview.jobs_added,
        jobs_existing=preview.jobs_existing,
        skipped=preview.skipped,
        warnings=preview.warnings,
        backup_path=backup_path,
    )
