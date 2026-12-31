from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.config import BRANCHES, PENDING_TERMINAL


@dataclass
class QueryFilters:
    branch: str = ""
    search: str = ""
    status: str = ""
    dept: str = ""
    start: str = ""
    end: str = ""


class ToolkitRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def list_devices(self, f: QueryFilters | None = None) -> list[sqlite3.Row]:
        f = f or QueryFilters()
        sql = "SELECT * FROM devices WHERE 1=1"
        params: list[Any] = []
        if f.branch:
            sql += " AND branch = ?"
            params.append(f.branch)
        if f.dept:
            sql += " AND dept = ?"
            params.append(f.dept)
        if f.status:
            sql += " AND status = ?"
            params.append(f.status)
        if f.search:
            sql += " AND lower(asset_id||' '||coalesce(device,'')||' '||coalesce(model,'')||' '||coalesce(serial,'')) LIKE ?"
            params.append(f"%{f.search.lower()}%")
        sql += " ORDER BY branch, asset_id"
        return self.conn.execute(sql, params).fetchall()

    def add_device(self, payload: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO devices(branch, asset_id, dept, device, model, serial, mfr, status, crit_alarm)
            VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (
                payload["branch"],
                payload["asset_id"],
                payload.get("dept", ""),
                payload.get("device", ""),
                payload.get("model", ""),
                payload.get("serial", ""),
                payload.get("mfr", ""),
                payload.get("status", "Active"),
                payload.get("crit_alarm", "N"),
            ),
        )

    def list_events(self, f: QueryFilters | None = None, pending_only: bool = False) -> list[sqlite3.Row]:
        f = f or QueryFilters()
        sql = "SELECT * FROM events WHERE 1=1"
        params: list[Any] = []
        if f.branch:
            sql += " AND branch = ?"
            params.append(f.branch)
        if f.status:
            sql += " AND status = ?"
            params.append(f.status)
        if f.start:
            sql += " AND event_date >= ?"
            params.append(f.start)
        if f.end:
            sql += " AND event_date <= ?"
            params.append(f.end)
        if f.search:
            sql += " AND lower(coalesce(asset_id,'')||' '||coalesce(device,'')||' '||coalesce(issue,'')||' '||coalesce(dept,'')) LIKE ?"
            params.append(f"%{f.search.lower()}%")
        if pending_only:
            placeholders = ",".join("?" for _ in PENDING_TERMINAL)
            sql += f" AND status NOT IN ({placeholders})"
            params.extend(PENDING_TERMINAL)
        sql += " ORDER BY event_date DESC, id DESC"
        return self.conn.execute(sql, params).fetchall()

    def add_event(self, payload: dict[str, Any]) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO events(
                branch, asset_id, event_date, event_type, dept, device, issue, tech,
                vendor_name, vendor_mobile, reporter, parts, downtime, cost, status,
                notes, root_cause, arrival_status, departure_status, corrected,
                safety_concern, safety_notes, verification
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                payload.get("branch", ""),
                payload.get("asset_id", ""),
                payload.get("event_date", date.today().isoformat()),
                payload.get("event_type", "Breakdown"),
                payload.get("dept", ""),
                payload.get("device", ""),
                payload.get("issue", ""),
                payload.get("tech", ""),
                payload.get("vendor_name", ""),
                payload.get("vendor_mobile", ""),
                payload.get("reporter", ""),
                payload.get("parts", ""),
                payload.get("downtime", ""),
                float(payload.get("cost") or 0),
                payload.get("status", "Open"),
                payload.get("notes", ""),
                payload.get("root_cause", ""),
                payload.get("arrival_status", ""),
                payload.get("departure_status", ""),
                payload.get("corrected", ""),
                payload.get("safety_concern", ""),
                payload.get("safety_notes", ""),
                payload.get("verification", ""),
            ),
        )
        return int(cur.lastrowid)

    def update_event_status(self, event_id: int, new_status: str) -> None:
        resolved = date.today().isoformat() if new_status in PENDING_TERMINAL else ""
        self.conn.execute(
            "UPDATE events SET status=?, resolved_date=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (new_status, resolved, event_id),
        )

    def list_requests(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM maintenance_requests ORDER BY id DESC").fetchall()

    def add_request(self, payload: dict[str, Any]) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO maintenance_requests(branch, device, dept, priority, requested_by, request_date, description, status)
            VALUES(?,?,?,?,?,?,?,?)
            """,
            (
                payload.get("branch", "Capital"),
                payload.get("device", ""),
                payload.get("dept", ""),
                payload.get("priority", "Medium"),
                payload.get("requested_by", ""),
                payload.get("request_date", date.today().isoformat()),
                payload.get("description", ""),
                payload.get("status", "New"),
            ),
        )
        return int(cur.lastrowid)

    def update_request_status(self, request_id: int, status: str) -> None:
        self.conn.execute("UPDATE maintenance_requests SET status=? WHERE id=?", (status, request_id))

    def next_work_order_number(self, branch: str) -> str:
        prefix = {"Capital": "CA", "Sharq": "SH", "Gharb": "GH"}.get(branch, "XX")
        value = self.conn.execute(
            "SELECT COUNT(*) AS c FROM work_orders WHERE branch=?", (branch,)
        ).fetchone()["c"]
        return f"WO-{prefix}-{str(value + 1).zfill(4)}"

    def add_work_order(self, payload: dict[str, Any]) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO work_orders(wo_number, branch, asset_id, title, priority, assigned_to, scheduled_date, description, status, created_from_request_id)
            VALUES(?,?,?,?,?,?,?,?,?,?)
            """,
            (
                payload["wo_number"],
                payload["branch"],
                payload.get("asset_id", ""),
                payload["title"],
                payload.get("priority", "Medium"),
                payload.get("assigned_to", ""),
                payload.get("scheduled_date", ""),
                payload.get("description", ""),
                payload.get("status", "Open"),
                payload.get("created_from_request_id"),
            ),
        )
        return int(cur.lastrowid)

    def list_work_orders(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM work_orders ORDER BY id DESC").fetchall()

    def update_work_order_status(self, order_id: int, status: str) -> None:
        completed_at = date.today().isoformat() if status == "Completed" else None
        self.conn.execute(
            "UPDATE work_orders SET status=?, completed_at=COALESCE(?, completed_at) WHERE id=?",
            (status, completed_at, order_id),
        )

    def list_gahar(self, branch: str = "", status: str = "") -> list[sqlite3.Row]:
        sql = "SELECT * FROM gahar_items WHERE 1=1"
        params: list[Any] = []
        if branch:
            sql += " AND branch = ?"
            params.append(branch)
        if status:
            sql += " AND status = ?"
            params.append(status)
        return self.conn.execute(sql + " ORDER BY id DESC", params).fetchall()

    def add_gahar_item(self, payload: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO gahar_items(branch, category, axis, requirement, status, evidence, owner, due_date, last_reviewed)
            VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (
                payload.get("branch", "Capital"),
                payload.get("category", ""),
                payload.get("axis", ""),
                payload.get("requirement", ""),
                payload.get("status", "Not Yet Assessed"),
                payload.get("evidence", ""),
                payload.get("owner", ""),
                payload.get("due_date", ""),
                payload.get("last_reviewed", ""),
            ),
        )

    def list_vendors(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM vendors ORDER BY vendor_name").fetchall()

    def add_vendor(self, payload: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO vendors(vendor_name, role_category, models_supplied, local_support, last_quoted_price, rating, notes)
            VALUES(?,?,?,?,?,?,?)
            """,
            (
                payload["vendor_name"],
                payload.get("role_category", ""),
                payload.get("models_supplied", ""),
                payload.get("local_support", ""),
                float(payload.get("last_quoted_price") or 0),
                payload.get("rating", ""),
                payload.get("notes", ""),
            ),
        )

    def list_suppliers(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM suppliers ORDER BY supplier_name").fetchall()

    def list_parts_history(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM parts_history ORDER BY event_date DESC").fetchall()

    def list_cost_reduction_log(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM cost_reduction_log ORDER BY log_date DESC, id DESC").fetchall()

    def list_ppm_jobs(
        self,
        branch: str = "",
        year: int | None = None,
        month: int | None = None,
        status: str = "",
        search: str = "",
    ) -> list[sqlite3.Row]:
        sql = """
            SELECT j.*, d.device, d.dept, d.floor, d.serial, d.criticality
            FROM ppm_jobs j
            LEFT JOIN devices d ON d.branch=j.branch AND d.asset_id=j.asset_id
            WHERE 1=1
        """
        params: list[Any] = []
        if branch:
            sql += " AND j.branch=?"
            params.append(branch)
        if year is not None:
            sql += " AND j.plan_year=?"
            params.append(year)
        if month is not None:
            sql += " AND j.scheduled_month=?"
            params.append(month)
        if status:
            sql += " AND j.status=?"
            params.append(status)
        if search:
            sql += """ AND lower(j.asset_id||' '||coalesce(d.device,'')||' '||
                coalesce(d.dept,'')||' '||coalesce(j.assigned_to,'')) LIKE ?"""
            params.append(f"%{search.lower()}%")
        sql += " ORDER BY j.plan_year, j.scheduled_month, j.branch, d.dept, d.device, j.asset_id"
        return self.conn.execute(sql, params).fetchall()

    def get_ppm_job(self, job_id: int) -> sqlite3.Row | None:
        return self.conn.execute(
            """SELECT j.*, d.device, d.dept, d.floor, d.serial, d.criticality
            FROM ppm_jobs j
            LEFT JOIN devices d ON d.branch=j.branch AND d.asset_id=j.asset_id
            WHERE j.id=?""",
            (job_id,),
        ).fetchone()

    def list_ppm_checklist_items(self, active_only: bool = True) -> list[sqlite3.Row]:
        where = "WHERE active=1" if active_only else ""
        return self.conn.execute(
            f"SELECT * FROM ppm_checklist_items {where} ORDER BY sort_order, id"
        ).fetchall()

    def add_ppm_checklist_item(self, label: str) -> int:
        if not label.strip():
            raise ValueError("Checklist item is required.")
        order = self.conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM ppm_checklist_items"
        ).fetchone()[0]
        cursor = self.conn.execute(
            "INSERT INTO ppm_checklist_items(label, sort_order) VALUES(?, ?)",
            (label.strip(), order),
        )
        return int(cursor.lastrowid)

    def update_ppm_checklist_item(self, item_id: int, label: str) -> None:
        if not label.strip():
            raise ValueError("Checklist item is required.")
        self.conn.execute(
            "UPDATE ppm_checklist_items SET label=? WHERE id=?",
            (label.strip(), item_id),
        )

    def deactivate_ppm_checklist_item(self, item_id: int) -> None:
        self.conn.execute("UPDATE ppm_checklist_items SET active=0 WHERE id=?", (item_id,))

    def complete_ppm_job(
        self,
        job_id: int,
        results: dict[int, tuple[str, str]],
        findings: str = "",
        completed_by: str = "",
    ) -> None:
        allowed = {"Pass", "Needs attention", "Not applicable"}
        with self.conn:
            job = self.get_ppm_job(job_id)
            if job is None:
                raise ValueError("PPM visit was not found.")
            if job["status"] == "Completed":
                raise ValueError("This PPM visit is already completed.")
            items = self.list_ppm_checklist_items()
            expected = {int(item["id"]) for item in items}
            if set(results) != expected:
                raise ValueError("Complete every current checklist item before submitting.")
            for item_id, (result, _notes) in results.items():
                if result not in allowed:
                    raise ValueError("Select a valid result for each checklist item.")

            completed_date = date.today().isoformat()
            checklist_notes = []
            for item in items:
                result, notes = results[int(item["id"])]
                text = f"{item['label']}: {result}"
                if notes.strip():
                    text += f" ({notes.strip()})"
                checklist_notes.append(text)
                self.conn.execute(
                        """INSERT INTO ppm_checklist_results(job_id, item_id, item_label, result, notes)
                        VALUES(?,?,?,?,?)
                        ON CONFLICT(job_id, item_id) DO UPDATE SET
                            item_label=excluded.item_label, result=excluded.result, notes=excluded.notes""",
                    (job_id, item["id"], item["label"], result, notes.strip()),
                )
            event_notes = f"Checklist: {'; '.join(checklist_notes)}"
            if findings.strip():
                event_notes += f"\nFindings: {findings.strip()}"
            event_cursor = self.conn.execute(
                """INSERT INTO events(
                    branch, asset_id, event_date, event_type, dept, device, issue,
                    tech, status, notes, resolved_date
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    job["branch"],
                    job["asset_id"],
                    completed_date,
                    "Preventive Maintenance",
                    job["dept"] or "",
                    job["device"] or "",
                    f"Scheduled PPM - {job['plan_year']}-{int(job['scheduled_month']):02d}",
                    completed_by.strip() or job["assigned_to"] or "",
                    "Resolved",
                    event_notes,
                    completed_date,
                ),
            )
            self.conn.execute(
                """UPDATE ppm_jobs SET status='Completed', findings=?, completed_by=?,
                completed_at=?, event_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (
                    findings.strip(),
                    completed_by.strip(),
                    completed_date,
                    event_cursor.lastrowid,
                    job_id,
                ),
            )

    def save_ppm_progress(
        self,
        job_id: int,
        results: dict[int, tuple[str, str]],
        findings: str = "",
        completed_by: str = "",
    ) -> None:
        allowed = {"Not checked", "Pass", "Needs attention", "Not applicable"}
        with self.conn:
            job = self.get_ppm_job(job_id)
            if job is None:
                raise ValueError("PPM visit was not found.")
            if job["status"] == "Completed":
                raise ValueError("This PPM visit is already completed.")
            items = self.list_ppm_checklist_items()
            expected = {int(item["id"]): item for item in items}
            if not set(results).issubset(expected):
                raise ValueError("The submitted checklist contains unknown items.")

            in_progress = False
            for item_id, (result, notes) in results.items():
                if result not in allowed:
                    raise ValueError("Select a valid checklist result.")
                if result != "Not checked" or notes.strip():
                    in_progress = True
                item = expected[item_id]
                self.conn.execute(
                    """INSERT INTO ppm_checklist_results(job_id, item_id, item_label, result, notes)
                    VALUES(?,?,?,?,?)
                    ON CONFLICT(job_id, item_id) DO UPDATE SET
                        item_label=excluded.item_label, result=excluded.result, notes=excluded.notes""",
                    (job_id, item_id, item["label"], result, notes.strip()),
                )
            self.conn.execute(
                """UPDATE ppm_jobs SET status=?,
                findings=CASE WHEN ? != '' THEN ? ELSE findings END,
                completed_by=CASE WHEN ? != '' THEN ? ELSE completed_by END,
                updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (
                    "In Progress" if in_progress else "Scheduled",
                    findings.strip(),
                    findings.strip(),
                    completed_by.strip(),
                    completed_by.strip(),
                    job_id,
                ),
            )

    def add_cost_reduction(self, payload: dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT INTO cost_reduction_log(log_date, branch, action, est_saving) VALUES(?,?,?,?)",
            (
                payload.get("log_date", date.today().isoformat()),
                payload.get("branch", ""),
                payload.get("action", ""),
                float(payload.get("est_saving") or 0),
            ),
        )

    def delete_cost_reduction(self, row_id: int) -> None:
        self.conn.execute("DELETE FROM cost_reduction_log WHERE id=?", (row_id,))

    def distinct_values(self, table: str, column: str) -> list[str]:
        if table not in {"devices", "events", "gahar_items"}:
            return []
        return [
            row[0]
            for row in self.conn.execute(
                f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL AND {column} != '' ORDER BY {column}"
            ).fetchall()
        ]

    def branch_counts(self, table: str) -> dict[str, int]:
        if table not in {"devices", "events"}:
            return {b: 0 for b in BRANCHES}
        counts = {b: 0 for b in BRANCHES}
        for row in self.conn.execute(f"SELECT branch, COUNT(*) c FROM {table} GROUP BY branch"):
            counts[row[0]] = row[1]
        return counts
