from __future__ import annotations

import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from app.kpi import days_open, pm_status
from app.repositories import QueryFilters, ToolkitRepository


class ToolkitService:
    def __init__(self, repo: ToolkitRepository):
        self.repo = repo

    def generate_placeholder_id(self, branch: str) -> str:
        prefix = {"Capital": "CA", "Sharq": "SH", "Gharb": "GH"}.get(branch, "XX")
        rows = self.repo.list_devices(QueryFilters(branch=branch, search="-TEMP-"))
        return f"{prefix}-TEMP-{str(len(rows) + 1).zfill(3)}"

    def add_device(self, payload: dict[str, Any]) -> None:
        if payload.get("no_id"):
            payload["asset_id"] = self.generate_placeholder_id(payload["branch"])
        if not payload.get("asset_id"):
            raise ValueError("Asset ID is required unless No ID is selected.")
        if not payload.get("device"):
            raise ValueError("Device name is required.")
        self.repo.add_device(payload)

    def log_event(self, payload: dict[str, Any]) -> int:
        if not payload.get("asset_id") and not payload.get("device"):
            raise ValueError("Provide Asset ID or device description.")
        payload.setdefault("event_date", date.today().isoformat())
        payload.setdefault("status", "Open")
        return self.repo.add_event(payload)

    def pending_summary(self, branch: str = "", status: str = "") -> dict[str, Any]:
        rows = self.repo.list_events(QueryFilters(branch=branch, status=status), pending_only=True)
        by_branch_status: dict[str, Counter[str]] = defaultdict(Counter)
        for r in rows:
            by_branch_status[r["branch"]][r["status"] or ""] += 1
        oldest = max((days_open(r["event_date"] or "") for r in rows), default=0)
        return {"rows": rows, "by_branch_status": by_branch_status, "total": len(rows), "oldest": oldest}

    def ppm_rows(self, branch: str = "", status_filter: str = "", search: str = "") -> list[dict[str, Any]]:
        rows = self.repo.list_devices(QueryFilters(branch=branch, search=search))
        out: list[dict[str, Any]] = []
        for row in rows:
            pm_lbl, pm_cls = pm_status(row["next_pm"] or "")
            cal_lbl, cal_cls = pm_status(row["next_cal"] or "")
            overall = "OK"
            if "crit" in (pm_cls, cal_cls):
                overall = "OVERDUE"
            elif "high" in (pm_cls, cal_cls):
                overall = "Due Soon"
            elif pm_lbl == "Not Scheduled" and cal_lbl == "Not Scheduled":
                overall = "Not Scheduled"
            item = dict(row)
            item["overall"] = overall
            out.append(item)
        if status_filter:
            out = [r for r in out if r["overall"] == status_filter]
        return out

    def export_csv(self, headers: list[str], rows: list[list[Any]], file_name: str) -> Path | None:
        from tkinter import filedialog

        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=file_name, filetypes=[("CSV", "*.csv")])
        if not path:
            return None
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)
        return Path(path)

    def create_work_order(self, payload: dict[str, Any]) -> int:
        if not payload.get("title"):
            raise ValueError("Work order title is required")
        payload["wo_number"] = self.repo.next_work_order_number(payload["branch"])
        return self.repo.add_work_order(payload)

    def complete_work_order(self, order_row: Any, cost: str = "", notes: str = "") -> None:
        self.repo.update_work_order_status(order_row["id"], "Completed")
        if order_row["asset_id"]:
            self.repo.add_event(
                {
                    "branch": order_row["branch"],
                    "asset_id": order_row["asset_id"],
                    "event_date": date.today().isoformat(),
                    "event_type": "Repair",
                    "issue": f"{order_row['title']} — {order_row['description'] or ''}".strip(" —"),
                    "tech": order_row["assigned_to"],
                    "vendor_name": order_row["assigned_to"],
                    "cost": cost,
                    "status": "Resolved",
                    "notes": (notes + (" | " if notes else "") + f"Closed from Work Order {order_row['wo_number']}.").strip(),
                }
            )

    def report_data(self, report_type: str, branch: str = "", start: str = "", end: str = "", asset_id: str = "") -> dict[str, Any]:
        events = self.repo.list_events(QueryFilters(branch=branch, start=start, end=end))
        devices = self.repo.list_devices(QueryFilters(branch=branch))
        if report_type == "monthly":
            return {
                "events": events,
                "breakdowns": sum(1 for e in events if e["event_type"] == "Breakdown"),
                "total_cost": sum(float(e["cost"] or 0) for e in events),
                "by_type": Counter(e["event_type"] or "Unspecified" for e in events),
            }
        if report_type == "device":
            return {
                "device": next((d for d in devices if d["asset_id"] == asset_id), None),
                "events": [e for e in events if e["asset_id"] == asset_id],
            }
        if report_type == "vendor":
            bucket: dict[str, dict[str, float]] = defaultdict(lambda: {"count": 0, "cost": 0.0})
            for e in events:
                name = e["vendor_name"] or e["tech"]
                if not name:
                    continue
                bucket[name]["count"] += 1
                bucket[name]["cost"] += float(e["cost"] or 0)
            return {"vendors": bucket}
        if report_type == "pending":
            pending = [e for e in events if (e["status"] or "") not in {"Resolved", "Decommissioned"}]
            return {"pending": pending}
        if report_type == "cost":
            by_branch: Counter[str] = Counter()
            by_dept: Counter[str] = Counter()
            for e in events:
                by_branch[e["branch"]] += float(e["cost"] or 0)
                if e["dept"]:
                    by_dept[e["dept"]] += float(e["cost"] or 0)
            return {"by_branch": by_branch, "by_dept": by_dept}
        return {"gahar": self.repo.list_gahar(branch=branch)}
