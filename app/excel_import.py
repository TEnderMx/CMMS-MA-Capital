from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.database import _row_hash

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover - surfaced as a friendly UI error
    load_workbook = None


FIELD_ALIASES = {
    "branch": ("branch", "facility", "site"),
    "asset_id": ("asset id", "asset_id", "asset", "id", "asset number"),
    "floor": ("floor", "location", "building/floor"),
    "dept": ("department", "dept", "unit"),
    "device": ("device", "device name", "equipment", "equipment name"),
    "device_ar": ("device ar", "arabic name"),
    "model": ("model", "model number"),
    "serial": ("serial", "serial number", "serial no"),
    "mfr": ("manufacturer", "mfr", "make"),
    "supplier": ("supplier", "supplier name"),
    "maint_vendor": ("maintenance vendor", "maint vendor", "service vendor"),
    "cal_vendor": ("calibration vendor", "cal vendor"),
    "site_engineer": ("site engineer", "engineer"),
    "service_contract": ("service contract", "contract"),
    "year_mfg": ("year manufactured", "year mfg", "manufacture year"),
    "status": ("status", "equipment status"),
    "criticality": ("criticality", "criticality level"),
    "crit_alarm": ("critical alarm", "crit alarm", "alarm device"),
    "last_pm": ("last pm", "last preventive maintenance"),
    "pm_freq": ("pm frequency", "pm freq"),
    "next_pm": ("next pm", "next preventive maintenance"),
    "last_cal": ("last calibration", "last cal"),
    "cal_freq": ("calibration frequency", "cal freq"),
    "next_cal": ("next calibration", "next cal"),
}

DEVICE_COLUMNS = tuple(FIELD_ALIASES)


@dataclass(frozen=True)
class ImportPreview:
    sheet: str
    rows_read: int
    additions: int
    updates: int
    removals: int
    skipped: int
    missing_columns: tuple[str, ...]
    backup_path: Path | None = None

    @property
    def summary(self) -> str:
        return (
            f"Sheet: {self.sheet}\n"
            f"Rows read: {self.rows_read}\n"
            f"New devices: {self.additions}\n"
            f"Updated devices: {self.updates}\n"
            f"Removed devices: {self.removals}\n"
            f"Skipped rows: {self.skipped}"
        )


class ExcelImportError(ValueError):
    pass


def _clean_header(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().replace("_", " ").split())


def _value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


def _column_map(headers: list[Any]) -> dict[str, int]:
    normalized = {_clean_header(value): index for index, value in enumerate(headers)}
    mapping: dict[str, int] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field] = normalized[alias]
                break
    return mapping


def read_device_rows(path: Path, sheet_name: str | None = None) -> tuple[str, list[dict[str, str]]]:
    if load_workbook is None:
        raise ExcelImportError("Excel import requires openpyxl. Install it with: pip install openpyxl")
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ExcelImportError("Please select an .xlsx or .xlsm Excel workbook.")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if not workbook.sheetnames:
            raise ExcelImportError("The workbook does not contain any worksheets.")
        selected = sheet_name or workbook.sheetnames[0]
        if selected not in workbook.sheetnames:
            raise ExcelImportError(f"Worksheet '{selected}' was not found.")
        sheet = workbook[selected]
        iterator = sheet.iter_rows(values_only=True)
        try:
            headers = list(next(iterator))
        except StopIteration as exc:
            raise ExcelImportError("The selected worksheet is empty.") from exc
        mapping = _column_map(headers)
        required = {"branch", "asset_id", "device"}
        missing = required - mapping.keys()
        if missing:
            raise ExcelImportError(
                "The worksheet must contain columns for: " + ", ".join(sorted(missing))
            )
        rows: list[dict[str, str]] = []
        for values in iterator:
            row = {field: _value(values[index] if index < len(values) else "") for field, index in mapping.items()}
            if not any(row.values()):
                continue
            rows.append(row)
        return selected, rows
    finally:
        workbook.close()


def preview_import(conn: sqlite3.Connection, path: Path, sheet_name: str | None = None) -> ImportPreview:
    sheet, rows = read_device_rows(path, sheet_name)
    existing = {
        (str(row["branch"]).strip(), str(row["asset_id"]).strip()): row
        for row in conn.execute("SELECT * FROM devices")
    }
    incoming: dict[tuple[str, str], dict[str, str]] = {}
    skipped = 0
    for row in rows:
        key = (row.get("branch", ""), row.get("asset_id", ""))
        if not all(key) or key in incoming:
            skipped += 1
            continue
        incoming[key] = row
    additions = sum(key not in existing for key in incoming)
    updates = sum(key in existing and _device_hash(row) != existing[key]["source_hash"] for key, row in incoming.items())
    removals = len(set(existing) - set(incoming))
    return ImportPreview(sheet, len(rows), additions, updates, removals, skipped, ())


def _device_hash(row: dict[str, str]) -> str:
    source = {
        "branch": row.get("branch", ""),
        "id": row.get("asset_id", ""),
        "floor": row.get("floor", ""),
        "dept": row.get("dept", ""),
        "device": row.get("device", ""),
        "deviceAr": row.get("device_ar", ""),
        "model": row.get("model", ""),
        "serial": row.get("serial", ""),
        "mfr": row.get("mfr", ""),
        "supplier": row.get("supplier", ""),
        "maintVendor": row.get("maint_vendor", ""),
        "calVendor": row.get("cal_vendor", ""),
        "siteEngineer": row.get("site_engineer", ""),
        "serviceContract": row.get("service_contract", ""),
        "yearMfg": row.get("year_mfg", ""),
        "status": row.get("status", ""),
        "criticality": row.get("criticality", ""),
        "critAlarm": row.get("crit_alarm", ""),
        "lastPM": row.get("last_pm", ""),
        "pmFreq": row.get("pm_freq", ""),
        "nextPM": row.get("next_pm", ""),
        "lastCal": row.get("last_cal", ""),
        "calFreq": row.get("cal_freq", ""),
        "nextCal": row.get("next_cal", ""),
    }
    return _row_hash(source)


def apply_import(conn: sqlite3.Connection, path: Path, sheet_name: str | None = None, backup_dir: Path | None = None) -> ImportPreview:
    preview = preview_import(conn, path, sheet_name)
    sheet, rows = read_device_rows(path, sheet_name)
    incoming: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        key = (row.get("branch", ""), row.get("asset_id", ""))
        if all(key):
            incoming[key] = row
    backup_path = None
    if backup_dir is not None:
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"biomedical_toolkit_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
        db_path = Path(conn.execute("PRAGMA database_list").fetchone()[2])
        conn.commit()
        shutil.copy2(db_path, backup_path)
    columns = [field for field in DEVICE_COLUMNS if field not in {"asset_id"}]
    try:
        conn.execute("BEGIN")
        for row in incoming.values():
            values = [row.get(column, "") for column in columns]
            values.extend([_device_hash(row), datetime.now().isoformat()])
            conn.execute(
                f"""INSERT INTO devices(asset_id, {', '.join(columns)}, source_hash, updated_at)
                VALUES(?, {', '.join('?' for _ in columns)}, ?, ?)
                ON CONFLICT(branch, asset_id) DO UPDATE SET
                {', '.join(f'{column}=excluded.{column}' for column in columns)},
                source_hash=excluded.source_hash, updated_at=excluded.updated_at""",
                [row.get("asset_id", ""), *values],
            )
        existing_keys = [(row[0], row[1]) for row in conn.execute("SELECT branch, asset_id FROM devices")]
        for branch, asset_id in set(existing_keys) - set(incoming):
            conn.execute("DELETE FROM devices WHERE branch=? AND asset_id=?", (branch, asset_id))
        conn.commit()
    except Exception:
        conn.rollback()
        if backup_path and backup_path.exists():
            shutil.copy2(backup_path, Path(conn.execute("PRAGMA database_list").fetchone()[2]))
        raise
    return ImportPreview(sheet, preview.rows_read, preview.additions, preview.updates, preview.removals, preview.skipped, preview.missing_columns, backup_path)
