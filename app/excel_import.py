from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from app.config import BRANCHES

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover
    load_workbook = None

from app.database import _row_hash

FIELD_ALIASES = {
    "branch": ("branch", "facility", "site"),
    "asset_id": (
        "asset id", "asset_id", "asset", "id", "asset number", "asset code",
        "asset no", "asset no.", "equipment id", "equipment code", "equipment no",
        "equipment no.", "tag id", "tag number", "tag no", "tag no.",
        "inventory id", "inventory number", "inventory no.", "s/n", "s / n",
        "serial number", "serial no", "serial no.",
    ),
    "floor": ("floor", "location", "building/floor"),
    "dept": ("department", "dept", "unit"),
    "device": ("device", "device name", "equipment", "equipment name"),
    "device_ar": ("device ar", "arabic name"),
    "model": ("model", "model number"),
    "serial": ("serial", "serial number", "serial no", "s/n", "s / n"),
    "mfr": ("manufacturer", "mfr", "make"),
    "supplier": ("supplier", "supplier name"),
    "maint_vendor": ("maintenance vendor", "maint vendor", "service vendor"),
    "cal_vendor": ("calibration vendor", "cal vendor"),
    "site_engineer": ("site engineer", "engineer"),
    "service_contract": ("service contract", "contract"),
    "year_mfg": ("year manufactured", "year mfg", "manufacture year"),
    "warranty_end": ("warranty end", "warranty expiry", "warranty expiration"),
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


class ExcelImportError(ValueError):
    pass


@dataclass(frozen=True)
class ImportPreview:
    sheet: str
    rows_read: int
    additions: int
    updates: int
    removals: int
    skipped: int
    backup_path: Path | None = None
    new_fields: tuple[str, ...] = ()

    @property
    def summary(self) -> str:
        return (
            f"Worksheet: {self.sheet}\n"
            f"Rows read: {self.rows_read}\n"
            f"New devices: {self.additions}\n"
            f"Updated devices: {self.updates}\n"
            f"Removed devices: {self.removals}\n"
            f"Skipped rows: {self.skipped}"
            + (f"\nNew Excel fields: {', '.join(self.new_fields)}" if self.new_fields else "")
        )


def _clean_header(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().replace("_", " ").split())


def _value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


def workbook_sheets(path: Path) -> list[str]:
    if load_workbook is None:
        raise ExcelImportError("Excel import requires openpyxl. Install the application dependencies first.")
    workbook = load_workbook(path, read_only=True)
    try:
        return list(workbook.sheetnames)
    finally:
        workbook.close()


def _column_map(headers: list[Any]) -> dict[str, int]:
    normalized = {_clean_header(value): index for index, value in enumerate(headers)}
    mapping: dict[str, int] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field] = normalized[alias]
                break
    return mapping


def _custom_column_map(headers: list[Any], known_columns: dict[str, int]) -> dict[str, tuple[int, str]]:
    used_indexes = set(known_columns.values())
    result: dict[str, tuple[int, str]] = {}
    for index, value in enumerate(headers):
        header = str(value or "").strip()
        normalized = _clean_header(header)
        if not normalized or index in used_indexes:
            continue
        slug = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")[:48] or f"field_{index + 1}"
        suffix = sha256(normalized.encode("utf-8")).hexdigest()[:8]
        result[f"excel_{slug}_{suffix}"] = (index, header)
    return result


def read_device_rows(
    path: Path, sheet_name: str | None = None
) -> tuple[str, list[dict[str, str]], dict[str, tuple[str, int]]]:
    if load_workbook is None:
        raise ExcelImportError("Excel import requires openpyxl. Install it with: pip install openpyxl")
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ExcelImportError("Please select an .xlsx or .xlsm workbook.")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        selected = sheet_name or workbook.sheetnames[0]
        if selected not in workbook.sheetnames:
            raise ExcelImportError(f"Worksheet '{selected}' was not found.")
        iterator = workbook[selected].iter_rows(values_only=True)
        try:
            headers = list(next(iterator))
        except StopIteration as exc:
            raise ExcelImportError("The selected worksheet is empty.") from exc
        mapping = _column_map(headers)
        missing = {"asset_id", "device"} - set(mapping)
        if missing:
            raise ExcelImportError("Missing required columns: " + ", ".join(sorted(missing)))
        custom_columns = _custom_column_map(headers, mapping)
        if "branch" not in mapping and len(BRANCHES) != 1:
            raise ExcelImportError("Missing required column: branch (or a configured single branch)")
        rows: list[dict[str, str]] = []
        for values in iterator:
            row = {field: _value(values[index] if index < len(values) else "") for field, index in mapping.items()}
            if "branch" not in mapping:
                row["branch"] = BRANCHES[0]
            row.update({
                column: _value(values[index] if index < len(values) else "")
                for column, (index, _header) in custom_columns.items()
            })
            if any(row.values()):
                rows.append(row)
        return selected, rows, {
            column: (header, index)
            for column, (index, header) in custom_columns.items()
        }
    finally:
        workbook.close()


def _device_hash(row: dict[str, str]) -> str:
    source = {"branch": row.get("branch", ""), "id": row.get("asset_id", "")}
    source.update({field: row.get(field, "") for field in DEVICE_COLUMNS if field != "asset_id"})
    source.update({field: value for field, value in row.items() if field not in DEVICE_COLUMNS})
    return _row_hash(source)


def _incoming(rows: list[dict[str, str]]) -> tuple[dict[tuple[str, str], dict[str, str]], int]:
    result: dict[tuple[str, str], dict[str, str]] = {}
    skipped = 0
    for row in rows:
        key = (row.get("branch", "").strip(), row.get("asset_id", "").strip())
        if not all(key) or key in result:
            skipped += 1
            continue
        result[key] = row
    return result, skipped


def preview_import(conn: sqlite3.Connection, path: Path, sheet_name: str | None = None) -> ImportPreview:
    sheet, rows, custom_columns = read_device_rows(path, sheet_name)
    incoming, skipped = _incoming([row for row in rows if row.get("branch", "").strip() in BRANCHES])
    skipped += sum(row.get("branch", "").strip() not in BRANCHES for row in rows)
    existing = {
        (row["branch"], row["asset_id"]): row
        for row in conn.execute("SELECT * FROM devices WHERE branch=?", (BRANCHES[0],))
    }
    updates = sum(
        key in existing and _device_hash(row) != (existing[key]["source_hash"] or "")
        for key, row in incoming.items()
    )
    known_fields = {
        row["column_name"]
        for row in conn.execute("SELECT column_name FROM device_custom_fields")
    }
    new_fields = tuple(
        header for column, (header, _position) in custom_columns.items()
        if column not in known_fields
    )
    return ImportPreview(
        sheet, len(rows), sum(key not in existing for key in incoming), updates,
        len(set(existing) - set(incoming)), skipped, new_fields=new_fields,
    )


def _backup_connection(conn: sqlite3.Connection, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    backup = sqlite3.connect(destination)
    try:
        conn.backup(backup)
        backup.commit()
    finally:
        backup.close()


def apply_import(
    conn: sqlite3.Connection,
    path: Path,
    sheet_name: str | None = None,
    backup_dir: Path | None = None,
) -> ImportPreview:
    preview = preview_import(conn, path, sheet_name)
    sheet, rows, custom_columns = read_device_rows(path, sheet_name)
    incoming, skipped = _incoming([row for row in rows if row.get("branch", "").strip() in BRANCHES])
    skipped += sum(row.get("branch", "").strip() not in BRANCHES for row in rows)
    backup_path = None
    if backup_dir is not None:
        backup_path = backup_dir / f"biomedical_toolkit_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
        _backup_connection(conn, backup_path)

    try:
        conn.execute("BEGIN IMMEDIATE")
        device_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(devices)")
        }
        for column, (header, position) in custom_columns.items():
            if column not in device_columns:
                conn.execute(f'ALTER TABLE devices ADD COLUMN "{column}" TEXT')
                device_columns.add(column)
            conn.execute(
                """INSERT INTO device_custom_fields(column_name, header, position)
                VALUES(?, ?, ?)
                ON CONFLICT(column_name) DO UPDATE SET
                    header=excluded.header, position=excluded.position""",
                (column, header, position),
            )
        columns = [*DEVICE_COLUMNS, *custom_columns]
        quoted_columns = [f'"{column}"' for column in columns]
        assignments = ", ".join(
            f'"{column}"=excluded."{column}"' for column in columns
        )
        for row in incoming.values():
            values = [row.get(column, "") for column in columns]
            conn.execute(
                f"""INSERT INTO devices({', '.join(quoted_columns)}, source_hash, updated_at)
                VALUES({', '.join('?' for _ in columns)}, ?, ?)
                ON CONFLICT(branch, asset_id) DO UPDATE SET {assignments},
                source_hash=excluded.source_hash, updated_at=excluded.updated_at""",
                [*values, _device_hash(row), datetime.now().isoformat()],
            )
        existing_keys = {
            (row["branch"], row["asset_id"])
            for row in conn.execute("SELECT branch, asset_id FROM devices WHERE branch=?", (BRANCHES[0],))
        }
        for branch, asset_id in existing_keys - set(incoming):
            conn.execute("DELETE FROM devices WHERE branch=? AND asset_id=?", (branch, asset_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return ImportPreview(
        sheet, preview.rows_read, preview.additions, preview.updates,
        preview.removals, skipped, backup_path, preview.new_fields,
    )
