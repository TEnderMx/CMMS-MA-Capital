from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.config import DB_PATH, LEGACY_DB_PATHS


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    floor TEXT,
    dept TEXT,
    device TEXT,
    device_ar TEXT,
    model TEXT,
    serial TEXT,
    mfr TEXT,
    supplier TEXT,
    maint_vendor TEXT,
    cal_vendor TEXT,
    site_engineer TEXT,
    service_contract TEXT,
    year_mfg TEXT,
    status TEXT,
    criticality TEXT,
    crit_alarm TEXT,
    warranty_end TEXT,
    last_pm TEXT,
    pm_freq TEXT,
    next_pm TEXT,
    last_cal TEXT,
    cal_freq TEXT,
    next_cal TEXT,
    source_hash TEXT UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(branch, asset_id)
);
CREATE TABLE IF NOT EXISTS device_custom_fields (
    column_name TEXT PRIMARY KEY,
    header TEXT NOT NULL,
    position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL,
    asset_id TEXT,
    event_date TEXT,
    event_type TEXT,
    dept TEXT,
    device TEXT,
    issue TEXT,
    tech TEXT,
    vendor_name TEXT,
    vendor_mobile TEXT,
    reporter TEXT,
    parts TEXT,
    downtime TEXT,
    cost REAL,
    status TEXT,
    notes TEXT,
    root_cause TEXT,
    arrival_status TEXT,
    departure_status TEXT,
    corrected TEXT,
    safety_concern TEXT,
    safety_notes TEXT,
    verification TEXT,
    resolved_date TEXT,
    source_hash TEXT UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS maintenance_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL,
    device TEXT,
    dept TEXT,
    priority TEXT,
    requested_by TEXT,
    request_date TEXT,
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'New',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS work_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wo_number TEXT UNIQUE NOT NULL,
    branch TEXT NOT NULL,
    asset_id TEXT,
    title TEXT NOT NULL,
    priority TEXT,
    assigned_to TEXT,
    scheduled_date TEXT,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'Open',
    created_from_request_id INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT,
    FOREIGN KEY(created_from_request_id) REFERENCES maintenance_requests(id)
);
CREATE TABLE IF NOT EXISTS vendors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_name TEXT NOT NULL,
    role_category TEXT,
    models_supplied TEXT,
    hospitals_using TEXT,
    contract_type TEXT,
    contract_start TEXT,
    contract_end TEXT,
    response_time_sla TEXT,
    actual_avg_response_time TEXT,
    spare_parts_lead_time TEXT,
    local_support TEXT,
    last_quoted_price REAL,
    currency TEXT,
    compliance_docs TEXT,
    rating TEXT,
    notes TEXT,
    source_hash TEXT UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_name TEXT NOT NULL,
    items_supplied TEXT,
    models TEXT,
    price REAL,
    currency TEXT,
    location TEXT,
    lead_time_days TEXT,
    last_order_date TEXT,
    contact TEXT,
    rating TEXT,
    notes TEXT,
    source_hash TEXT UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS parts_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT,
    part TEXT,
    vendor TEXT,
    cost REAL,
    event_date TEXT,
    asset_id TEXT,
    device TEXT,
    dept TEXT,
    source_hash TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS gahar_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL,
    source_row INTEGER,
    category TEXT,
    axis TEXT,
    requirement TEXT NOT NULL,
    status TEXT,
    evidence TEXT,
    owner TEXT,
    due_date TEXT,
    last_reviewed TEXT,
    source_hash TEXT UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS cost_reduction_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    log_date TEXT NOT NULL,
    branch TEXT,
    action TEXT NOT NULL,
    est_saving REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ppm_checklist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ppm_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    serial TEXT,
    plan_year INTEGER NOT NULL,
    scheduled_month INTEGER NOT NULL,
    risk_level TEXT,
    interval_months INTEGER,
    assigned_to TEXT,
    status TEXT NOT NULL DEFAULT 'Scheduled',
    findings TEXT,
    completed_by TEXT,
    completed_at TEXT,
    event_id INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(branch, asset_id, plan_year, scheduled_month)
);
CREATE TABLE IF NOT EXISTS ppm_checklist_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES ppm_jobs(id),
    item_id INTEGER NOT NULL REFERENCES ppm_checklist_items(id),
    item_label TEXT NOT NULL,
    result TEXT NOT NULL,
    notes TEXT,
    UNIQUE(job_id, item_id)
);
CREATE TABLE IF NOT EXISTS ppm_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def _row_hash(row: dict[str, Any]) -> str:
    payload = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@contextmanager
def get_connection(db_path: Path | str = DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database(db_path: Path | str = DB_PATH) -> None:
    db_file = Path(db_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    if not db_file.exists() and db_file.resolve() == Path(DB_PATH).resolve():
        legacy = next((path for path in LEGACY_DB_PATHS if path != db_file and path.is_file()), None)
        if legacy:
            legacy_conn = sqlite3.connect(legacy)
            target_conn = sqlite3.connect(db_file)
            try:
                legacy_conn.backup(target_conn)
            except Exception:
                target_conn.close()
                db_file.unlink(missing_ok=True)
                raise
            finally:
                legacy_conn.close()
                target_conn.close()
    with get_connection(db_file) as conn:
        conn.executescript(SCHEMA_SQL)
        device_columns = {row["name"] for row in conn.execute("PRAGMA table_info(devices)")}
        if "warranty_end" not in device_columns:
            conn.execute("ALTER TABLE devices ADD COLUMN warranty_end TEXT")
        ppm_job_columns = {row["name"] for row in conn.execute("PRAGMA table_info(ppm_jobs)")}
        if "serial" not in ppm_job_columns:
            conn.execute("ALTER TABLE ppm_jobs ADD COLUMN serial TEXT")
        checklist_count = conn.execute("SELECT COUNT(*) FROM ppm_checklist_items").fetchone()[0]
        if checklist_count == 0:
            conn.executemany(
                "INSERT INTO ppm_checklist_items(label, sort_order) VALUES(?, ?)",
                [
                    ("Inspect exterior, cables, plugs, and connectors per approved procedure", 1),
                    ("Check normal operation and indicators per manufacturer guidance", 2),
                    ("Check included accessories and power supply", 3),
                    ("Review service and calibration labels and due dates", 4),
                    ("Record findings and escalate failed or unsafe conditions per facility procedure", 5),
                ],
            )
