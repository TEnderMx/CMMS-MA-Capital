from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.config import BRANCHES, DB_PATH, HTML_SOURCE_PATH, LEGACY_DB_PATHS
from app.seed_loader import load_seed_data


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


def _seed_table(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    for row in rows:
        with conn:
            pass


def _seed(conn: sqlite3.Connection, html_source: Path) -> None:
    if not html_source.exists():
        return
    data = load_seed_data(html_source)
    capital_only = lambda key: [
        row for row in data[key] if row.get("branch", BRANCHES[0]) == BRANCHES[0]
    ]

    conn.executemany(
        """
        INSERT OR IGNORE INTO devices(
            branch, asset_id, floor, dept, device, device_ar, model, serial, mfr, supplier,
            maint_vendor, cal_vendor, site_engineer, service_contract, year_mfg, status,
            criticality, crit_alarm, last_pm, pm_freq, next_pm, last_cal, cal_freq, next_cal, source_hash
        ) VALUES(:branch,:asset_id,:floor,:dept,:device,:device_ar,:model,:serial,:mfr,:supplier,
            :maint_vendor,:cal_vendor,:site_engineer,:service_contract,:year_mfg,:status,
            :criticality,:crit_alarm,:last_pm,:pm_freq,:next_pm,:last_cal,:cal_freq,:next_cal,:source_hash)
        """,
        [
            {
                "branch": r.get("branch", ""),
                "asset_id": r.get("id", ""),
                "floor": r.get("floor", ""),
                "dept": r.get("dept", ""),
                "device": r.get("device", ""),
                "device_ar": r.get("deviceAr", ""),
                "model": r.get("model", ""),
                "serial": r.get("serial", ""),
                "mfr": r.get("mfr", ""),
                "supplier": r.get("supplier", ""),
                "maint_vendor": r.get("maintVendor", ""),
                "cal_vendor": r.get("calVendor", ""),
                "site_engineer": r.get("siteEngineer", ""),
                "service_contract": r.get("serviceContract", ""),
                "year_mfg": r.get("yearMfg", ""),
                "status": r.get("status", ""),
                "criticality": r.get("criticality", ""),
                "crit_alarm": r.get("critAlarm", ""),
                "last_pm": r.get("lastPM", ""),
                "pm_freq": r.get("pmFreq", ""),
                "next_pm": r.get("nextPM", ""),
                "last_cal": r.get("lastCal", ""),
                "cal_freq": r.get("calFreq", ""),
                "next_cal": r.get("nextCal", ""),
                "source_hash": _row_hash(r),
            }
            for r in capital_only("DEVICE_DATA")
        ],
    )

    conn.executemany(
        """
        INSERT OR IGNORE INTO events(
            branch, asset_id, event_date, event_type, dept, device, issue, tech, vendor_name,
            vendor_mobile, reporter, parts, downtime, cost, status, notes, root_cause, arrival_status,
            departure_status, corrected, safety_concern, safety_notes, verification, resolved_date, source_hash
        ) VALUES(:branch,:asset_id,:event_date,:event_type,:dept,:device,:issue,:tech,:vendor_name,
            :vendor_mobile,:reporter,:parts,:downtime,:cost,:status,:notes,:root_cause,:arrival_status,
            :departure_status,:corrected,:safety_concern,:safety_notes,:verification,:resolved_date,:source_hash)
        """,
        [
            {
                "branch": r.get("branch", ""),
                "asset_id": r.get("asset", ""),
                "event_date": r.get("date", ""),
                "event_type": r.get("type", ""),
                "dept": r.get("dept", ""),
                "device": r.get("device", ""),
                "issue": r.get("issue", ""),
                "tech": r.get("tech", ""),
                "vendor_name": r.get("vendorName", ""),
                "vendor_mobile": r.get("vendorMobile", ""),
                "reporter": r.get("reporter", ""),
                "parts": r.get("parts", ""),
                "downtime": r.get("downtime", ""),
                "cost": float(r.get("cost") or 0),
                "status": r.get("status", ""),
                "notes": r.get("notes", ""),
                "root_cause": r.get("rootCause", ""),
                "arrival_status": r.get("arrivalStatus", ""),
                "departure_status": r.get("departureStatus", ""),
                "corrected": r.get("corrected", ""),
                "safety_concern": r.get("safetyConcern", ""),
                "safety_notes": r.get("safetyNotes", ""),
                "verification": r.get("verification", ""),
                "resolved_date": r.get("resolvedDate", ""),
                "source_hash": _row_hash(r),
            }
            for r in capital_only("EVENT_DATA")
        ],
    )

    conn.executemany(
        """
        INSERT OR IGNORE INTO vendors(
            vendor_name, role_category, models_supplied, hospitals_using, contract_type,
            contract_start, contract_end, response_time_sla, actual_avg_response_time,
            spare_parts_lead_time, local_support, last_quoted_price, currency,
            compliance_docs, rating, notes, source_hash
        ) VALUES(:vendor_name,:role_category,:models_supplied,:hospitals_using,:contract_type,
            :contract_start,:contract_end,:response_time_sla,:actual_avg_response_time,
            :spare_parts_lead_time,:local_support,:last_quoted_price,:currency,:compliance_docs,
            :rating,:notes,:source_hash)
        """,
        [
            {
                "vendor_name": r.get("Vendor Name", ""),
                "role_category": r.get("Product/Equipment Category", ""),
                "models_supplied": r.get("Models Supplied", ""),
                "hospitals_using": r.get("Hospitals Using", ""),
                "contract_type": r.get("Contract Type", ""),
                "contract_start": r.get("Contract Start", ""),
                "contract_end": r.get("Contract End", ""),
                "response_time_sla": r.get("Response Time SLA", ""),
                "actual_avg_response_time": r.get("Actual Avg Response Time", ""),
                "spare_parts_lead_time": r.get("Spare Parts Lead Time", ""),
                "local_support": r.get("Local Support (Egypt)", ""),
                "last_quoted_price": float(r.get("Last Quoted Price") or 0),
                "currency": r.get("Currency", ""),
                "compliance_docs": r.get("Compliance Docs on File", ""),
                "rating": str(r.get("Rating (1-5)", "")),
                "notes": r.get("Notes", ""),
                "source_hash": _row_hash(r),
            }
            for r in data["VENDOR_DATA"]
        ],
    )

    conn.executemany(
        """
        INSERT OR IGNORE INTO suppliers(
            supplier_name, items_supplied, models, price, currency, location,
            lead_time_days, last_order_date, contact, rating, notes, source_hash
        ) VALUES(:supplier_name,:items_supplied,:models,:price,:currency,:location,
            :lead_time_days,:last_order_date,:contact,:rating,:notes,:source_hash)
        """,
        [
            {
                "supplier_name": r.get("Supplier Name", ""),
                "items_supplied": r.get("Items / Parts Supplied", ""),
                "models": r.get("Compatible Device Models", ""),
                "price": float(r.get("Price") or 0),
                "currency": r.get("Currency", ""),
                "location": r.get("Location", ""),
                "lead_time_days": str(r.get("Delivery Lead Time (days)", "")),
                "last_order_date": r.get("Last Order Date", ""),
                "contact": r.get("Contact", ""),
                "rating": str(r.get("Rating (1-5)", "")),
                "notes": r.get("Notes", ""),
                "source_hash": _row_hash(r),
            }
            for r in data["SUPPLIER_DATA"]
        ],
    )

    conn.executemany(
        """
        INSERT OR IGNORE INTO parts_history(
            branch, part, vendor, cost, event_date, asset_id, device, dept, source_hash
        ) VALUES(:branch,:part,:vendor,:cost,:event_date,:asset_id,:device,:dept,:source_hash)
        """,
        [
            {
                "branch": r.get("branch", ""),
                "part": r.get("part", ""),
                "vendor": r.get("vendor", ""),
                "cost": float(r.get("cost") or 0),
                "event_date": r.get("date", ""),
                "asset_id": r.get("asset", ""),
                "device": r.get("device", ""),
                "dept": r.get("dept", ""),
                "source_hash": _row_hash(r),
            }
            for r in capital_only("PARTS_HISTORY_DATA")
        ],
    )

    conn.executemany(
        """
        INSERT OR IGNORE INTO gahar_items(
            branch, source_row, category, axis, requirement, status,
            evidence, owner, due_date, last_reviewed, source_hash
        ) VALUES(:branch,:source_row,:category,:axis,:requirement,:status,
            :evidence,:owner,:due_date,:last_reviewed,:source_hash)
        """,
        [
            {
                "branch": r.get("branch", ""),
                "source_row": int(r.get("_row") or 0),
                "category": r.get("category", ""),
                "axis": r.get("axis", ""),
                "requirement": r.get("requirement", ""),
                "status": r.get("status", ""),
                "evidence": r.get("evidence", ""),
                "owner": r.get("owner", ""),
                "due_date": r.get("dueDate", ""),
                "last_reviewed": r.get("lastReviewed", ""),
                "source_hash": _row_hash(r),
            }
            for r in capital_only("GAHAR_DATA")
        ],
    )

    conn.execute(
        "INSERT INTO meta(key, value) VALUES('seed_loaded', CURRENT_TIMESTAMP) ON CONFLICT(key) DO UPDATE SET value=excluded.value"
    )


def initialize_database(db_path: Path | str = DB_PATH, html_source: Path | str = HTML_SOURCE_PATH) -> None:
    db_file = Path(db_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    html_path = Path(html_source)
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
        _seed(conn, html_path)
